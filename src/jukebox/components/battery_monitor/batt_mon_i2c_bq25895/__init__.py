# RPi-Jukebox-RFID Version 3
# Copyright (c) See file LICENSE in project root folder

"""Battery monitor for boards with a TI BQ25895 charger (e.g. UPS HATs)

Besides the battery voltage the charger reports whether it charges, what powers
the system, the charge current and faults. Everything is published as
``batt_status`` and shown on the settings page.

The chip is read through the kernel's ``/dev/i2c-N`` interface, so no extra
Python package is needed.

Configuration (``jukebox.yaml``)::

    modules:
      named:
        battmon: battery_monitor.batt_mon_i2c_bq25895
    battmon:
      bq25895:
        bus: 1
        address: 0x6A
"""

import ctypes
import fcntl
import logging
import os
import time

import jukebox.cfghandler
import jukebox.plugs as plugs
from components.battery_monitor import BatteryMonitorBase

logger = logging.getLogger('jb.battmon.bq25895')

batt_mon = None

# Register numbers
REG_ILIM = 0x00
REG_ADC_CTRL = 0x02
REG_CHG_CTRL = 0x03
REG_ICHG = 0x04
REG_ITERM = 0x05
REG_VREG = 0x06
REG_TIMER = 0x07
REG_STATUS = 0x0B
REG_FAULT = 0x0C
REG_VBAT = 0x0E
REG_VSYS = 0x0F
REG_TS = 0x10
REG_VBUS = 0x11
REG_ICHG_ADC = 0x12
REG_IDPM = 0x13
READ_REGISTERS = (REG_ILIM, REG_ICHG, REG_ITERM, REG_VREG, REG_TIMER, REG_STATUS,
                  REG_FAULT, REG_VBAT, REG_VSYS, REG_TS, REG_VBUS, REG_ICHG_ADC, REG_IDPM)

CONV_START = 0x80   # REG02: start a one-shot ADC conversion (self-clearing)
CONV_RATE = 0x40    # REG02: continuous conversion; cleared for one-shot
WD_RESET = 0x40     # REG03: kick the watchdog
SYS_MIN_MASK = 0x0E  # REG03: minimum system voltage; 0 = 3.0 V keeps the monitor alive on battery

# Keys (not display texts) so the web app can translate them
INPUT_SOURCE = ['none', 'usb-sdp', 'usb-cdp', 'usb-dcp', 'hv-dcp',
                'unknown-adapter', 'non-standard-adapter', 'otg']
CHARGE_STATE = ['not-charging', 'pre-charge', 'fast-charge', 'done']
CHARGER_FAULT = [None, 'input', 'thermal-shutdown', 'safety-timer']
NTC_STATE = {0: 'normal', 2: 'warm', 3: 'cool', 5: 'cold', 6: 'hot'}

# Rough single-cell LiPo/Li-ion curve, mV -> %. Only meaningful at low load.
SOC_CURVE = {3300: 0, 3500: 10, 3600: 25, 3700: 45, 3800: 60,
             3900: 75, 4000: 85, 4100: 93, 4200: 100}


def bits(value, high, low):
    """The bit field value[high:low]"""
    return (value >> low) & ((1 << (high - low + 1)) - 1)


def decode(regs):
    """Turn raw register values into the published status fields

    ``regs`` maps register number -> byte. The fault register must already be
    the second read (it latches).
    """
    status = regs[REG_STATUS]
    fault = regs[REG_FAULT]

    faults = []
    if fault & 0x80:
        faults.append('watchdog')
    if fault & 0x40:
        faults.append('boost')
    charger_fault = CHARGER_FAULT[bits(fault, 5, 4)]
    if charger_fault:
        faults.append(charger_fault)
    if fault & 0x08:
        faults.append('battery-overvoltage')
    ntc_code = bits(fault, 2, 0)

    charge_state = CHARGE_STATE[bits(status, 4, 3)]
    vbus_good = bool(regs[REG_VBUS] & 0x80)
    return {
        'vbat_mv': 2304 + 20 * bits(regs[REG_VBAT], 6, 0),
        'vsys_mv': 2304 + 20 * bits(regs[REG_VSYS], 6, 0),
        'vbus_mv': (2600 + 100 * bits(regs[REG_VBUS], 6, 0)) if vbus_good else 0,
        'charge_current_ma': 50 * bits(regs[REG_ICHG_ADC], 6, 0),
        'charge_state': charge_state,
        'input_source': INPUT_SOURCE[bits(status, 7, 5)],
        'power_good': bool(status & 0x04),
        'ntc': NTC_STATE.get(ntc_code, f'unknown-{ntc_code}'),
        'ntc_percent': round(21 + 0.465 * bits(regs[REG_TS], 6, 0), 1),
        'input_limit_active': bool(regs[REG_IDPM] & 0x40),
        'input_limit_ma': 100 + 50 * bits(regs[REG_IDPM], 5, 0),
        'faults': faults,
        'setpoints': {
            'input_limit_ma': 100 + 50 * bits(regs[REG_ILIM], 5, 0),
            'charge_current_ma': 64 * bits(regs[REG_ICHG], 6, 0),
            'charge_voltage_mv': round(3840 + 16 * bits(regs[REG_VREG], 7, 2)),
            'precharge_current_ma': 64 + 64 * bits(regs[REG_ITERM], 7, 4),
            'termination_current_ma': 64 + 64 * bits(regs[REG_ITERM], 3, 0),
        },
    }


class _I2cMsg(ctypes.Structure):
    _fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16),
                ('len', ctypes.c_uint16), ('buf', ctypes.c_void_p)]


class _I2cRdwrData(ctypes.Structure):
    _fields_ = [('msgs', ctypes.POINTER(_I2cMsg)), ('nmsgs', ctypes.c_uint32)]


I2C_RDWR = 0x0707
I2C_M_RD = 0x0001


class I2CRegisters:
    """Read and write single-byte registers via /dev/i2c-N (no extra packages)"""

    def __init__(self, bus, address):
        self.address = address
        self._fd = os.open(f'/dev/i2c-{bus}', os.O_RDWR)

    def read(self, register):
        reg = ctypes.c_uint8(register)
        value = ctypes.c_uint8(0)
        msgs = (_I2cMsg * 2)(
            _I2cMsg(self.address, 0, 1, ctypes.cast(ctypes.byref(reg), ctypes.c_void_p)),
            _I2cMsg(self.address, I2C_M_RD, 1, ctypes.cast(ctypes.byref(value), ctypes.c_void_p)),
        )
        data = _I2cRdwrData(msgs, 2)
        fcntl.ioctl(self._fd, I2C_RDWR, data)
        return value.value

    def write(self, register, value):
        payload = (ctypes.c_uint8 * 2)(register, value)
        msgs = (_I2cMsg * 1)(
            _I2cMsg(self.address, 0, 2, ctypes.cast(payload, ctypes.c_void_p)),
        )
        fcntl.ioctl(self._fd, I2C_RDWR, _I2cRdwrData(msgs, 1))

    def close(self):
        os.close(self._fd)


def read_all(bus, sleep=time.sleep):
    """Trigger a fresh conversion and read all registers; returns raw values

    Mirrors the vendor procedure: keep the system monitor alive on battery
    (minimum system voltage 3.0 V), kick the watchdog and run a one-shot ADC
    conversion.
    """
    bus.write(REG_CHG_CTRL, (bus.read(REG_CHG_CTRL) & ~SYS_MIN_MASK) | WD_RESET)
    bus.write(REG_ADC_CTRL, (bus.read(REG_ADC_CTRL) & ~CONV_RATE) | CONV_START)
    for _ in range(30):
        sleep(0.1)
        if not bus.read(REG_ADC_CTRL) & CONV_START:
            break

    regs = {}
    for register in READ_REGISTERS:
        regs[register] = bus.read(register)
    # The fault register latches: the first read reports the old fault, the second the current state.
    regs[REG_FAULT] = bus.read(REG_FAULT)
    return regs


class battmon_bq25895(BatteryMonitorBase.BattmonBase):
    """Battery Monitor based on a BQ25895 charger"""

    SOC_CURVE = SOC_CURVE

    def __init__(self, cfg, bus=None):
        self._bus = bus
        self._bus_number = cfg.setndefault('battmon', 'bq25895', 'bus', value=1)
        self._address = cfg.setndefault('battmon', 'bq25895', 'address', value=0x6A)
        self._readout = None
        self._read_failed = False
        super().__init__(cfg, logger)

    def init_batt_mon_hw(self, num, denom):
        if self._bus is None:
            self._bus = I2CRegisters(self._bus_number, self._address)

    def _sample(self):
        self._readout = decode(read_all(self._bus))
        return self._readout

    def get_batt_voltage(self):
        return self._sample()['vbat_mv']

    def get_charging(self, batt_voltage_mV, batt_voltage_mV_slow):
        # The charger knows; no need to guess from the voltage trend.
        readout = self._readout
        return int(bool(readout) and readout['charge_state'] in ('pre-charge', 'fast-charge'))

    def get_extra_status(self):
        readout = self._readout
        if not readout:
            return {}
        return {key: readout[key] for key in (
            'vbus_mv', 'vsys_mv', 'charge_current_ma', 'charge_state', 'input_source',
            'power_good', 'ntc', 'faults')}

    def publish_status(self):
        try:
            super().publish_status()
        except OSError as error:
            # Log the first failure only, not every 5 seconds
            if not self._read_failed:
                logger.error(f"Cannot read the BQ25895: {error}")
            self._read_failed = True
        else:
            self._read_failed = False


@plugs.finalize
def finalize():
    global batt_mon
    cfg = jukebox.cfghandler.get_handler('jukebox')
    batt_mon = battmon_bq25895(cfg)
    plugs.register(batt_mon, name='batt_mon')


@plugs.atexit
def atexit(**ignored_kwargs):
    global batt_mon
    batt_mon.status_thread.close()
