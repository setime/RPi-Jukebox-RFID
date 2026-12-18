import importlib
import sys
from unittest.mock import MagicMock

import pytest

import jukebox.plugs as plugs


def _passthrough(obj=None, **ignored_kwargs):
    if obj is None:
        return lambda decorated: decorated
    return obj


@pytest.fixture
def bq(monkeypatch):
    for name in ('finalize', 'atexit', 'initialize'):
        monkeypatch.setattr(plugs, name, _passthrough)
    sys.modules.pop('components.battery_monitor.batt_mon_i2c_bq25895', None)
    module = importlib.import_module('components.battery_monitor.batt_mon_i2c_bq25895')
    yield module
    sys.modules.pop('components.battery_monitor.batt_mon_i2c_bq25895', None)


def regs(**overrides):
    """Register dump of a battery-only system, with named overrides"""
    values = {
        0x00: 0x08,   # input limit 500 mA
        0x04: 0x08,   # charge setpoint 512 mA
        0x05: 0x11,   # precharge/termination 128 mA
        0x06: 0x5E,   # charge voltage 4.208 V
        0x07: 0x9D,
        0x0B: 0x00,   # no input, not charging, power not good
        0x0C: 0x00,   # no faults
        0x0E: 0x5B,   # 91 -> 4124 mV
        0x0F: 0x5A,   # 90 -> 4104 mV
        0x10: 0x40,   # 64 -> 50.8 %
        0x11: 0x00,   # no VBUS
        0x12: 0x00,
        0x13: 0x00,
    }
    names = {'status': 0x0B, 'fault': 0x0C, 'vbat': 0x0E, 'vsys': 0x0F, 'ts': 0x10,
             'vbus': 0x11, 'ichg': 0x12, 'idpm': 0x13}
    for name, value in overrides.items():
        values[names[name]] = value
    return values


def test_bits_extracts_fields(bq):
    assert bq.bits(0b10110100, 7, 5) == 0b101
    assert bq.bits(0xFF, 6, 0) == 0x7F
    assert bq.bits(0b1000, 3, 3) == 1


def test_battery_only_system(bq):
    out = bq.decode(regs())

    assert out['vbat_mv'] == 4124
    assert out['vsys_mv'] == 4104
    assert out['vbus_mv'] == 0
    assert out['input_source'] == 'none'
    assert out['power_good'] is False
    assert out['charge_state'] == 'not-charging'
    assert out['charge_current_ma'] == 0
    assert out['faults'] == []
    assert out['ntc'] == 'normal'
    assert out['ntc_percent'] == 50.8


def test_fast_charging_from_a_usb_adapter(bq):
    # DCP adapter (3) << 5, fast charge (2) << 3, power good
    out = bq.decode(regs(status=(3 << 5) | (2 << 3) | 0x04, vbus=0x80 | 24, ichg=17,
                         idpm=0x40 | 10))

    assert out['input_source'] == 'usb-dcp'
    assert out['charge_state'] == 'fast-charge'
    assert out['power_good'] is True
    assert out['vbus_mv'] == 5000
    assert out['charge_current_ma'] == 850
    assert out['input_limit_active'] is True
    assert out['input_limit_ma'] == 600


@pytest.mark.parametrize('code, state', [(0, 'not-charging'), (1, 'pre-charge'),
                                         (2, 'fast-charge'), (3, 'done')])
def test_charge_states(bq, code, state):
    assert bq.decode(regs(status=code << 3))['charge_state'] == state


@pytest.mark.parametrize('code, source', list(enumerate(
    ['none', 'usb-sdp', 'usb-cdp', 'usb-dcp', 'hv-dcp', 'unknown-adapter',
     'non-standard-adapter', 'otg'])))
def test_input_sources(bq, code, source):
    assert bq.decode(regs(status=code << 5))['input_source'] == source


def test_vbus_reads_zero_unless_it_is_good(bq):
    assert bq.decode(regs(vbus=24))['vbus_mv'] == 0
    assert bq.decode(regs(vbus=0x80 | 24))['vbus_mv'] == 5000


def test_faults_are_decoded_into_keys(bq):
    # watchdog, boost, charger input fault (1), battery OVP, NTC cool (3)
    out = bq.decode(regs(fault=0x80 | 0x40 | (1 << 4) | 0x08 | 3))

    assert out['faults'] == ['watchdog', 'boost', 'input', 'battery-overvoltage']
    assert out['ntc'] == 'cool'


@pytest.mark.parametrize('code, name', [(0, None), (1, 'input'), (2, 'thermal-shutdown'),
                                        (3, 'safety-timer')])
def test_charger_faults(bq, code, name):
    faults = bq.decode(regs(fault=code << 4))['faults']
    assert faults == ([name] if name else [])


@pytest.mark.parametrize('code, name', [(2, 'warm'), (3, 'cool'), (5, 'cold'), (6, 'hot'),
                                        (1, 'unknown-1')])
def test_ntc_states(bq, code, name):
    assert bq.decode(regs(fault=code))['ntc'] == name


def test_setpoints(bq):
    setpoints = bq.decode(regs())['setpoints']
    assert setpoints == {
        'input_limit_ma': 500,
        'charge_current_ma': 512,
        'charge_voltage_mv': 4208,
        'precharge_current_ma': 128,
        'termination_current_ma': 128,
    }


class FakeBus:
    """Register file that logs writes and needs a few polls to finish a conversion"""

    def __init__(self, values, conversion_polls=3, latched_fault=0x80):
        self.values = dict(values)
        self.values.setdefault(0x02, 0x1D)
        self.values.setdefault(0x03, 0x1A)
        self.log = []
        self.conversion_polls = conversion_polls
        self.latched_fault = latched_fault
        self.fault_reads = 0

    def read(self, register):
        self.log.append(('r', register))
        if register == 0x02 and self.values[0x02] & 0x80:
            self.conversion_polls -= 1
            if self.conversion_polls <= 0:
                self.values[0x02] &= ~0x80
        if register == 0x0C:
            self.fault_reads += 1
            if self.fault_reads == 1:
                return self.latched_fault
        return self.values[register]

    def write(self, register, value):
        self.log.append(('w', register, value))
        self.values[register] = value


def test_read_all_follows_the_vendor_procedure(bq):
    bus = FakeBus(regs())
    sleeps = []

    out = bq.read_all(bus, sleep=sleeps.append)

    writes = [entry for entry in bus.log if entry[0] == 'w']
    assert writes[0] == ('w', 0x03, (0x1A & ~0x0E) | 0x40)    # SYS_MIN 3.0 V, kick watchdog
    assert writes[1] == ('w', 0x02, (0x1D & ~0x40) | 0x80)    # one-shot conversion
    assert len(sleeps) == 3                                    # waited for the conversion
    assert out[0x0E] == 0x5B


def test_conversion_wait_is_bounded(bq):
    bus = FakeBus(regs(), conversion_polls=10 ** 6)
    sleeps = []

    bq.read_all(bus, sleep=sleeps.append)

    assert len(sleeps) == 30


def test_latched_fault_register_is_read_twice_and_the_second_value_wins(bq):
    bus = FakeBus(regs(fault=0x00), latched_fault=0x80)

    out = bq.read_all(bus, sleep=lambda s: None)

    assert bus.fault_reads == 2
    assert out[0x0C] == 0x00
    assert bq.decode(out)['faults'] == []


class Config:
    def __init__(self, **values):
        self.values = values

    def setndefault(self, *keys, value):
        return self.values.get(keys[-1], value)


@pytest.fixture
def plugin(bq, monkeypatch):
    class FakeTimer:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def close(self):
            pass

    publisher = MagicMock()
    monkeypatch.setattr(bq.BatteryMonitorBase.multitimer, 'GenericEndlessTimerClass', FakeTimer)
    monkeypatch.setattr(bq.BatteryMonitorBase.jukebox.publishing, 'get_publisher',
                        lambda: publisher)
    monkeypatch.setattr(bq, 'read_all', lambda bus, sleep=None: bus.current)

    def make(values):
        bus = MagicMock()
        bus.current = values
        monitor = bq.battmon_bq25895(Config(), bus=bus)
        return monitor, bus, publisher

    return make


def test_status_is_published_with_charger_details(plugin):
    monitor, _, publisher = plugin(regs(
        status=(3 << 5) | (2 << 3) | 0x04, vbus=0x80 | 24, ichg=17))

    monitor.publish_status()

    topic, status = publisher.send.call_args.args
    assert topic == 'batt_status'
    assert status['charging'] == 1
    assert status['charge_state'] == 'fast-charge'
    assert status['vbus_mv'] == 5000
    assert status['charge_current_ma'] == 850
    assert status['input_source'] == 'usb-dcp'
    assert status['power_good'] is True
    assert status['faults'] == []
    assert 0 < status['soc'] <= 100


@pytest.mark.parametrize('code, charging', [(0, 0), (1, 1), (2, 1), (3, 0)])
def test_charging_flag_comes_from_the_charger_not_the_voltage_trend(plugin, code, charging):
    monitor, _, publisher = plugin(regs(status=code << 3))

    monitor.publish_status()

    assert publisher.send.call_args.args[1]['charging'] == charging


def test_battery_only_publishes_no_input_and_not_charging(plugin):
    monitor, _, publisher = plugin(regs())

    monitor.publish_status()

    status = publisher.send.call_args.args[1]
    assert (status['charging'], status['vbus_mv'], status['input_source']) == (0, 0, 'none')


def test_state_of_charge_uses_the_lipo_curve(bq, plugin):
    monitor, bus, publisher = plugin(regs(vbat=70))   # 2304 + 70 * 20 = 3704 mV

    monitor.publish_status()

    assert publisher.send.call_args.args[1]['soc'] in range(44, 47)    # ~45 %


def test_read_errors_are_logged_once_and_do_not_raise(bq, plugin, caplog):
    monitor, _, publisher = plugin(regs())
    monitor.publish_status()
    publisher.send.reset_mock()

    def broken(bus, sleep=None):
        raise OSError(121, 'Remote I/O error')

    bq.read_all = broken
    with caplog.at_level('ERROR', logger='jb.battmon.bq25895'):
        monitor.publish_status()
        monitor.publish_status()

    publisher.send.assert_not_called()
    assert len([r for r in caplog.records if 'Cannot read the BQ25895' in r.message]) == 1


def test_recovers_after_a_read_error(bq, plugin):
    monitor, bus, publisher = plugin(regs())
    original = bq.read_all

    def broken(bus, sleep=None):
        raise OSError('boom')

    bq.read_all = broken
    monitor.publish_status()
    bq.read_all = original
    monitor.publish_status()

    publisher.send.assert_called_once()
