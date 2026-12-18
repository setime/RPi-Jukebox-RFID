# RPi-Jukebox-RFID Version 3
# Copyright (c) See file LICENSE in project root folder

import ipaddress
import json
import os
import shutil
import subprocess
import logging
import jukebox.plugs as plugin
import jukebox.cfghandler
import jukebox.publishing
import jukebox.speaking_text
from jukebox.multitimer import GenericEndlessTimerClass

logger = logging.getLogger('jb.host.lnx')
cfg = jukebox.cfghandler.get_handler('jukebox')

# In debug mode, shutdown and reboot command are not actually executed
IS_DEBUG = False
try:
    IS_DEBUG = cfg.setndefault('host', 'debug_mode', value=False)
except Exception:
    pass


# ---------------------------------------------------------------------------
# Shutdown / Reboot
# ---------------------------------------------------------------------------
@plugin.register
def shutdown():
    """Shutdown the host machine"""
    logger.info('Shutting down host system now')
    debug_flag = '-k' if IS_DEBUG else ''
    # Detach the shell and wait 1 second before command execution
    # for return value to pass up the RPC call stack.
    # The return value has no meaning itself, but the RPC call stack should complete correctly
    # In order to really detach the shell command, we also need to detach the pipes for outputs
    # If omit that, there is a dead lock and the service will not shut down properly
    # This works on the RPi w/o further authentication, on other machines a systemctl reboot may work better
    # If authentication is required, the command will simply not execute and time out
    ret = subprocess.run(f'(sleep 1; sudo shutdown {debug_flag} -h now) &', shell=True, capture_output=False,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                         stdin=subprocess.DEVNULL)
    if ret.returncode != 0:
        logger.error(f"{ret.stdout}")
    if IS_DEBUG:
        logger.info('Skipping system command due to debug mode')
    logger.info('Shutdown command dispatched to host')


@plugin.register
def reboot():
    """Reboot the host machine"""
    logger.info('Rebooting down host system now')
    debug_flag = '-k' if IS_DEBUG else ''
    ret = subprocess.run(f'(sleep 1; sudo shutdown {debug_flag} -r now) &', shell=True, capture_output=False,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                         stdin=subprocess.DEVNULL)
    if ret.returncode != 0:
        logger.error(f"{ret.stdout}")
    if IS_DEBUG:
        logger.info('Reboot command skipped due to debug mode')
    logger.info('Reboot command dispatched to host')


@plugin.register
def jukebox_is_service():
    """Check if current Jukebox process is running as a service"""
    ret = subprocess.run(['systemctl', 'show', '--user', '--property', 'MainPID', '--value', 'jukebox-daemon'],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
                         stdin=subprocess.DEVNULL)
    if ret.returncode != 0:
        msg = f"Error in finding service PID: {ret.stdout}"
        logger.error(msg)
        pid = 0
    else:
        try:
            pid = int(ret.stdout.decode().strip())
        except Exception as e:
            logger.error(f"{e.__class__.__name__}: {e}")
            pid = 0

    return pid == os.getpid()


@plugin.register
def is_any_jukebox_service_active():
    """Check if a Jukebox service is running

    > [!NOTE]
    > Does not have the be the current app, that is running as a service!
    """
    ret = subprocess.run(["systemctl", "--user", "show", "jukebox-daemon", "--property", "ActiveState", "--value"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
                         stdin=subprocess.DEVNULL)
    if ret.returncode != 0:
        logger.error(f"Error in finding service state: {ret.stdout}")
        is_active = False
    else:
        try:
            is_active = ret.stdout.decode().strip() == 'active'
        except Exception as e:
            logger.error(f"{e.__class__.__name__}: {e}")
            is_active = False
    return is_active


@plugin.register
def restart_service():
    """Restart Jukebox App if running as a service"""
    msg = ''
    if not jukebox_is_service():
        msg = "I am not running as a service! Doing nothing"
    else:
        ret = subprocess.run('(sleep 1; systemctl --user restart jukebox-daemon.service) &', shell=True, capture_output=False,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                             stdin=subprocess.DEVNULL)
        if ret.returncode != 0:
            msg = f"Error in restarting service: {ret.stdout}"
    if not msg:
        msg = 'Restart service request dispatched successfully to host'
    logger.info(msg)
    return msg


@plugin.register()
def get_disk_usage(path='/'):
    """Return the disk usage in Megabytes as dictionary for RPC export"""
    [t, u, f] = shutil.disk_usage(path)
    return {'total': round(t / 1024 / 1024), 'used': round(u / 1024 / 1024), 'free': round(f / 1024 / 1024)}


# ---------------------------------------------------------------------------
# Temperature
# ---------------------------------------------------------------------------
timer_temperature: GenericEndlessTimerClass


@plugin.register
def get_cpu_temperature():
    """Get the CPU temperature with single decimal point

    No error handling: this is expected to take place up-level!"""
    with open('/sys/class/thermal/thermal_zone0/temp') as f:
        temperature = float(f.readline()) / 1000.0
        temperature = round(temperature, 1)
    return temperature


@plugin.register
def publish_cpu_temperature():
    _publish_cpu_temperature()


def _publish_cpu_temperature():
    global timer_temperature
    try:
        temperature = get_cpu_temperature()
    except Exception as e:
        logger.warning(f"CPU temperature sensor unavailable. Disabling temperature publisher. "
                       f"{e.__class__.__name__}: {e}")
        # If there was an error reading the temperature, the is no sense in keeping the timer alive and running
        # into the same problem again
        timer_temperature.cancel()
        # Revoke Temperature from publisher
        jukebox.publishing.get_publisher().revoke('host.temperature.cpu')
        return False
    else:
        # May be called from different threads: get thread-correct publisher instance
        jukebox.publishing.get_publisher().send('host.temperature.cpu', str(temperature))
        return True


# ---------------------------------------------------------------------------
# Network
# ---------------------------------------------------------------------------

@plugin.register
def get_ip_address():
    """
    Get the IP address
    """
    p = subprocess.run(['hostname', '-I'], capture_output=True)
    if p.returncode == 0:
        ip_address = p.stdout.strip().decode()
    else:
        ip_address = '127.0.0.1'

    # only get first if multiple adresses are present (ipv4/ipv6)
    ip_address = ip_address.split(' ')[0]
    return ip_address


def _nmcli(*args, sudo=False):
    cmd = (['sudo'] if sudo else []) + ['nmcli', *args]
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
                          stdin=subprocess.DEVNULL, text=True, timeout=15)


def _nm_default_interface():
    """Interface of the default route, falling back to the first connected non-loopback device"""
    ret = subprocess.run(['ip', '-4', 'route', 'show', 'default'], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, check=False, text=True)
    for line in ret.stdout.splitlines():
        parts = line.split()
        if 'dev' in parts:
            return parts[parts.index('dev') + 1]
    ret = _nmcli('-t', '-f', 'DEVICE,STATE', 'device', 'status')
    for line in ret.stdout.splitlines():
        device, _, state = line.rpartition(':')
        if state == 'connected' and device != 'lo':
            return device
    return None


def _nm_active_connection(interface):
    ret = _nmcli('-g', 'GENERAL.CONNECTION', 'device', 'show', interface)
    name = ret.stdout.strip()
    return name if ret.returncode == 0 and name and name != '--' else None


@plugin.register
def get_network_config():
    """Get the IP configuration of the active network connection (NetworkManager only)

    Returns a dict. `supported` is False if NetworkManager is not available or no connection is active.
    """
    if not command_exists('nmcli'):
        return {'supported': False, 'reason': 'nmcli-not-found'}
    try:
        interface = _nm_default_interface()
        connection = _nm_active_connection(interface) if interface else None
        if not connection:
            return {'supported': False, 'reason': 'no-active-connection'}

        ret = _nmcli('-t', '-f', 'ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns,ipv6.method',
                     'connection', 'show', connection)
        if ret.returncode != 0:
            logger.error(f"nmcli error: {ret.stderr}")
            return {'supported': False, 'reason': 'nmcli-error'}
        values = {}
        for line in ret.stdout.splitlines():
            key, _, value = line.partition(':')
            values[key] = value

        address, prefix = '', 24
        first = values.get('ipv4.addresses', '').split(',')[0].strip()
        if first and first != '--':
            try:
                iface = ipaddress.ip_interface(first)
                address, prefix = str(iface.ip), iface.network.prefixlen
            except ValueError:
                pass
        dns = values.get('ipv4.dns', '').replace('\\:', ':')
        return {
            'supported': True,
            'interface': interface,
            'connection': connection,
            'static': values.get('ipv4.method') == 'manual',
            'ip': address,
            'prefix': prefix,
            'gateway': '' if values.get('ipv4.gateway', '--') == '--' else values.get('ipv4.gateway', ''),
            'dns': '' if dns in ('', '--') else dns,
            'ipv6': values.get('ipv6.method') not in ('disabled', 'ignore'),
            'current_ip': get_ip_address(),
        }
    except Exception as e:
        logger.error(f"{e.__class__.__name__}: {e}")
        return {'supported': False, 'reason': 'error'}


@plugin.register
def set_network_config(static, ip='', prefix=24, gateway='', dns='', ipv6=True):
    """Set static IPv4 / DHCP and enable/disable IPv6 on the active connection (NetworkManager only)

    The connection is re-activated after a short delay, so the RPC reply still gets through.
    Note that the device may get a new address and the web UI will have to be reopened.
    """
    static, ipv6 = bool(static), bool(ipv6)
    cfg_now = get_network_config()
    if not cfg_now.get('supported'):
        return {'error': {'code': -1, 'message': f"Network configuration not supported: {cfg_now.get('reason')}"}}

    args = []
    try:
        if static:
            prefix = int(prefix)
            if not 1 <= prefix <= 30:
                raise ValueError('Prefix length must be between 1 and 30')
            address = ipaddress.IPv4Interface(f'{ip}/{prefix}')
            gw = ipaddress.IPv4Address(gateway)
            if gw not in address.network or gw == address.ip:
                raise ValueError('Gateway must be a different address in the same subnet')
            if address.ip in (address.network.network_address, address.network.broadcast_address):
                raise ValueError('Invalid host address for this subnet')
            dns_list = [str(ipaddress.IPv4Address(d.strip())) for d in dns.replace(';', ',').replace(' ', ',').split(',')
                        if d.strip()] or [str(gw)]
            args += ['ipv4.method', 'manual', 'ipv4.addresses', str(address), 'ipv4.gateway', str(gw),
                     'ipv4.dns', ','.join(dns_list)]
        else:
            args += ['ipv4.method', 'auto', 'ipv4.addresses', '', 'ipv4.gateway', '', 'ipv4.dns', '']
    except ValueError as e:
        return {'error': {'code': -1, 'message': str(e)}}
    args += ['ipv6.method', 'auto' if ipv6 else 'disabled']

    connection = cfg_now['connection']
    ret = _nmcli('connection', 'modify', connection, *args, sudo=True)
    if ret.returncode != 0:
        msg = f"Error setting network config: {ret.stderr.strip()}"
        logger.error(msg)
        return {'error': {'code': -1, 'message': msg}}

    # Re-activate detached; the connection drops briefly, so this must not block the RPC reply
    subprocess.Popen(['sh', '-c', 'sleep 2; exec sudo nmcli connection up "$1"', 'sh', connection],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                     start_new_session=True)
    logger.info(f"Network config of '{connection}' changed (static={static}, ipv6={ipv6}); reconnecting")
    return 'ok'


@plugin.register
def say_my_ip(option='full'):
    ip_address = get_ip_address()

    if option == 'short':
        ip_address = ip_address.split('.')[3]

    ip_address = ip_address.replace('.', '. ')

    jukebox.speaking_text.say(ip_address)


# ---------------------------------------------------------------------------
# MISC
# ---------------------------------------------------------------------------
@plugin.register()
def wlan_disable_power_down(card=None):
    """Turn off power management of wlan. Keep RPi reachable via WLAN

    This must be done after every reboot
    card=None takes card from configuration file"""
    if card is None:
        card = cfg.setndefault('host', 'wlan_power', 'card', value='wlan0')
    logger.info(f'Disable power down management of {card}')
    ret = subprocess.run(['sudo', 'iwconfig', card, 'power', 'off'],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    if ret.returncode != 0:
        logger.error(f"{ret.stdout}")


@plugin.register
def get_autohotspot_status():
    """Get the status of the auto hotspot feature"""
    status = 'not-installed'

    if os.path.isfile("/etc/systemd/system/autohotspot.service"):
        status = 'inactive'

        ret = subprocess.run(['systemctl', 'is-active', 'autohotspot.timer'],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
                            stdin=subprocess.DEVNULL)
        # 0 = active, 3 = inactive
        if ret.returncode == 0 or ret.returncode == 3:
            try:
                status = ret.stdout.decode().strip()
            except Exception as e:
                logger.error(f"{e.__class__.__name__}: {e}")
                return {'error': {'code': -1, 'message': e}}
        else:
            msg = f"Error 'get_autohotspot_status': {ret.stdout} (Code: {ret.returncode})"
            logger.error(msg)
            return {'error': {'code': -1, 'message': msg}}

    return status


@plugin.register()
def stop_autohotspot():
    """Stop auto hotspot functionality

    Stopping and disabling the timer and running the service one last time manually
    """
    if os.path.isfile("/etc/systemd/system/autohotspot.service"):
        # Stop timer
        subprocess.run(['sudo', '/usr/bin/systemctl', 'stop', 'autohotspot.timer'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        # Prevent start after system restart
        subprocess.run(['sudo', '/usr/bin/systemctl', 'disable', 'autohotspot.timer'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        # Prevent start after system restart (should always be disabled, but make sure)
        subprocess.run(['sudo', '/usr/bin/systemctl', 'disable', 'autohotspot.service'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

        subprocess.run(['sudo', '/usr/bin/systemctl', 'start', 'autohotspot.service'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

        return 'inactive'
    else:
        logger.info("Skipping since no autohotspot functionality is installed.")
        return 'not-installed'


@plugin.register()
def start_autohotspot():
    """Start auto hotspot functionality

    Enabling and starting the timer (timer will start the service)
    """
    if os.path.isfile("/etc/systemd/system/autohotspot.service"):
        # Enable start after system restart
        subprocess.run(['sudo', '/usr/bin/systemctl', 'enable', 'autohotspot.timer'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        # Start timer (starts the service immediately)
        subprocess.run(['sudo', '/usr/bin/systemctl', 'start', 'autohotspot.timer'],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)

        return 'active'
    else:
        logger.info("Skipping since no autohotspot functionality is installed.")
        return 'not-installed'


# ---------------------------------------------------------------------------
# Privileged settings, applied through the root helper
# ---------------------------------------------------------------------------
APPLY_SETTINGS_HELPER = '/usr/lib/phoniebox/apply-settings'


def _apply_settings(*args, stdin=None):
    """Run the whitelisted root helper and return its parsed JSON answer"""
    ret = subprocess.run(['sudo', '-n', APPLY_SETTINGS_HELPER, *args], input=stdin,
                         capture_output=True, text=True, check=False)
    try:
        answer = json.loads(ret.stdout)
    except ValueError:
        logger.error(f"Settings helper failed ({ret.returncode}): {ret.stderr.strip()}")
        raise RuntimeError('Settings helper is not available')
    if 'error' in answer:
        raise RuntimeError(answer['error'])
    return answer['result']


@plugin.register
def get_samba_status():
    """Get whether the Samba file share is installed and enabled"""
    return _apply_settings('samba', 'status')


@plugin.register
def set_samba(enabled, password=None):
    """Enable (password required) or disable the Samba file share"""
    if not enabled:
        return _apply_settings('samba', 'disable')
    if not isinstance(password, str):
        raise ValueError('A password is required to enable Samba')
    return _apply_settings('samba', 'enable', stdin=password + '\n')


@plugin.register
def get_interface_status():
    """Whether the SPI, I2C and serial interfaces for RFID readers are enabled"""
    return _apply_settings('interface', 'status')


@plugin.register
def enable_interface(name):
    """Enable the SPI, I2C or serial interface; takes effect after a reboot"""
    if name not in ('spi', 'i2c', 'serial'):
        raise ValueError('Unknown interface')
    return _apply_settings('interface', 'enable', name)


@plugin.register
def get_hostname():
    """Get the device's host name"""
    return _apply_settings('hostname', 'get')['hostname']


@plugin.register
def set_hostname(name):
    """Set the device's host name; takes full effect after a reboot"""
    if not isinstance(name, str):
        raise ValueError('A host name is required')
    return _apply_settings('hostname', 'set', stdin=name + '\n')['hostname']


# ---------------------------------------------------------------------------
# First-run setup wizard state
# ---------------------------------------------------------------------------
def _settings_marker_path():
    loaded_from = getattr(cfg, '_loaded_from', None)
    if not loaded_from:
        return None
    return os.path.join(os.path.dirname(loaded_from), '.existing-install')


@plugin.register
def get_setup_state():
    """State of the first-run setup wizard

    done: wizard completed or skipped. existing: the package was installed over
    existing settings, so the wizard should ask before changing anything.
    """
    marker = _settings_marker_path()
    return {'done': bool(cfg.getn('setup', 'done', default=False)),
            'existing': bool(marker and os.path.exists(marker))}


@plugin.register
def complete_setup():
    """Mark the first-run setup wizard as done so it is not shown again"""
    cfg.setn('setup', 'done', value=True)
    cfg.save()
    logger.info('First-run setup marked as done')
    return {'done': True}


# ---------------------------------------------------------------------------
# RPi-only stuff
# ---------------------------------------------------------------------------
THROTTLE_CODES = {
    0x1: "under-voltage detected",
    0x2: "ARM frequency capped",
    0x4: "currently throttled",
    0x8: "soft temperature limit active",
    0x10000: "under-voltage has occurred",
    0x20000: "ARM frequency capped has occurred",
    0x40000: "throttling has occurred",
    0x80000: "soft temperature limit has occurred"
}


def command_exists(command):
    ret = shutil.which(command)
    return ret is not None


@plugin.register
def hdmi_power_down():
    """Power down HDMI circuits to save power if no display is connected

    This must be done after every reboot"""
    success = False
    commandname = "tvservice"
    if command_exists(commandname):
        logger.info('Power down HDMI circuits')
        ret = subprocess.run(['sudo', commandname, '-o'],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        if ret.returncode != 0:
            logger.error(f"{ret.stdout}")
        else:
            success = True
    else:
        logger.info('Power down HDMI not available on this system')

    return success


def filter_throttle_codes(code):
    for error, msg in THROTTLE_CODES.items():
        if code & error > 0:
            yield msg


@plugin.register
def get_throttled():
    commandname = "vcgencmd"
    if command_exists(commandname):
        # https://www.raspberrypi.org/documentation/computers/os.html#get_throttled
        ret = subprocess.run(['sudo', commandname, 'get_throttled'],
                            stdout=subprocess.PIPE, check=False)
        if ret.returncode != 0:
            status_string = f"Error in subprocess with code: {ret.returncode}"
            logger.error(status_string)
        else:
            try:
                status_code = int(ret.stdout.decode().strip().split('0x')[1], base=16)
            except Exception as e:
                status_string = f"Error in interpreting return value: {e.__class__.__name__}: {e}"
                logger.error(status_string)
            else:
                if status_code == 0:
                    status_string = "All OK - not throttled"
                else:
                    # Decode the bit array after we have handled all the possible exceptions
                    status_string = "Warning: " + ', '.join(filter_throttle_codes(status_code))
    else:
        logger.info('Throttled state not available on this system')
        status_string = "Not available"

    return status_string


# ---------------------------------------------------------------------------
# Init
# ---------------------------------------------------------------------------
@plugin.initialize
def initialize():
    wlan_power = cfg.setndefault('host', 'wlan_power', 'disable_power_down', value=True)
    card = cfg.setndefault('host', 'wlan_power', 'card', value='wlan0')
    if wlan_power:
        wlan_disable_power_down(card)
    hdmi_off = cfg.setndefault('host', 'rpi', 'hdmi_power_down', value=False)
    if hdmi_off:
        hdmi_power_down()


@plugin.finalize
def finalize():
    global timer_temperature
    enabled = cfg.setndefault('host', 'publish_temperature', 'enabled', value=True)
    wait_time = cfg.setndefault('host', 'publish_temperature', 'timer_interval_sec', value=5)
    timer_temperature = GenericEndlessTimerClass('host.timer.cputemp', wait_time, publish_cpu_temperature)
    timer_temperature.__doc__ = "Endless timer for publishing CPU temperature"
    # Note: Since timer_temperature is an instance of a class from a different module,
    # auto-registration would register it with that module. Manually set package to this plugin module
    plugin.register(timer_temperature, name='timer_temperature', package=plugin.loaded_as(__name__))
    if enabled and _publish_cpu_temperature():
        timer_temperature.start()


@plugin.atexit
def atexit(**ignored_kwargs):
    global timer_temperature
    timer_temperature.close()
    return timer_temperature.timer_thread
