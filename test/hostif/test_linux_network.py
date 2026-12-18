import importlib
import subprocess
import sys

import pytest

import jukebox.plugs as plugin


def _passthrough_decorator(obj=None, **ignored_kwargs):
    if obj is None:
        return lambda decorated: decorated
    return obj


@pytest.fixture
def hostif_linux(monkeypatch):
    for name in ('register', 'initialize', 'finalize', 'atexit'):
        monkeypatch.setattr(plugin, name, _passthrough_decorator)
    monkeypatch.setattr(plugin, 'loaded_as', lambda ignored_name: 'host')
    publishing = sys.modules.get('jukebox.publishing') or importlib.import_module(
        'jukebox.publishing')
    monkeypatch.setattr(sys.modules['jukebox'], 'publishing', publishing, raising=False)
    sys.modules.pop('components.hostif.linux', None)
    module = importlib.import_module('components.hostif.linux')
    yield module
    sys.modules.pop('components.hostif.linux', None)


def result(stdout='', returncode=0, stderr=''):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


@pytest.fixture
def nm(hostif_linux, monkeypatch):
    """A fake NetworkManager: `show` output is configurable, `modify` is recorded."""
    state = {'show': '', 'modify_args': None, 'modify_result': result(), 'reconnects': 0}

    def fake_nmcli(*args, sudo=False):
        if args[:2] == ('connection', 'modify'):
            assert sudo, 'changing a connection needs sudo'
            state['modify_args'] = list(args[3:])
            return state['modify_result']
        if args[-3:-1] == ('connection', 'show'):
            return result(state['show'])
        raise AssertionError(f'unexpected nmcli call {args}')

    class FakePopen:
        def __init__(self, *args, **kwargs):
            state['reconnects'] += 1

    monkeypatch.setattr(hostif_linux, 'command_exists', lambda command: True)
    monkeypatch.setattr(hostif_linux, '_nm_default_interface', lambda: 'wlan0')
    monkeypatch.setattr(hostif_linux, '_nm_active_connection', lambda interface: 'home')
    monkeypatch.setattr(hostif_linux, 'get_ip_address', lambda: '192.168.0.82')
    monkeypatch.setattr(hostif_linux, '_nmcli', fake_nmcli)
    monkeypatch.setattr(hostif_linux.subprocess, 'Popen', FakePopen)
    return state


def show(ipv4_method='auto', ipv6_method='auto', addresses='--', gateway='--', dns='--'):
    return (f'ipv4.method:{ipv4_method}\nipv4.addresses:{addresses}\n'
            f'ipv4.gateway:{gateway}\nipv4.dns:{dns}\nipv6.method:{ipv6_method}\n')


@pytest.mark.parametrize('method, expected', [('manual', True), ('auto', False)])
def test_static_flag_is_true_only_for_manual_ipv4(hostif_linux, nm, method, expected):
    nm['show'] = show(ipv4_method=method)
    assert hostif_linux.get_network_config()['static'] is expected


@pytest.mark.parametrize('method, enabled', [
    ('auto', True), ('dhcp', True), ('link-local', True), ('manual', True),
    ('disabled', False), ('ignore', False),
])
def test_ipv6_flag_means_enabled(hostif_linux, nm, method, enabled):
    nm['show'] = show(ipv6_method=method)
    assert hostif_linux.get_network_config()['ipv6'] is enabled


def test_static_connection_details_are_parsed(hostif_linux, nm):
    nm['show'] = show('manual', addresses='192.168.0.50/24', gateway='192.168.0.1',
                      dns='192.168.0.1')
    config = hostif_linux.get_network_config()
    assert (config['ip'], config['prefix'], config['gateway'], config['dns']) == (
        '192.168.0.50', 24, '192.168.0.1', '192.168.0.1')
    assert config['current_ip'] == '192.168.0.82'


def test_dhcp_connection_has_empty_static_fields(hostif_linux, nm):
    nm['show'] = show()
    config = hostif_linux.get_network_config()
    assert (config['ip'], config['gateway'], config['dns']) == ('', '', '')


def test_unsupported_without_networkmanager(hostif_linux, monkeypatch):
    monkeypatch.setattr(hostif_linux, 'command_exists', lambda command: False)
    assert hostif_linux.get_network_config()['supported'] is False


@pytest.mark.parametrize('ipv6, method', [(True, 'auto'), (False, 'disabled')])
def test_ipv6_switch_maps_to_auto_or_disabled(hostif_linux, nm, ipv6, method):
    nm['show'] = show()
    assert hostif_linux.set_network_config(False, ipv6=ipv6) == 'ok'
    args = nm['modify_args']
    assert args[args.index('ipv6.method') + 1] == method


def test_turning_static_off_returns_to_dhcp_and_clears_addresses(hostif_linux, nm):
    nm['show'] = show('manual', addresses='192.168.0.50/24', gateway='192.168.0.1')
    hostif_linux.set_network_config(False)
    args = nm['modify_args']
    assert args[args.index('ipv4.method') + 1] == 'auto'
    for key in ('ipv4.addresses', 'ipv4.gateway', 'ipv4.dns'):
        assert args[args.index(key) + 1] == ''
    assert nm['reconnects'] == 1


def test_turning_static_on_sets_manual_address_gateway_and_default_dns(hostif_linux, nm):
    nm['show'] = show()
    assert hostif_linux.set_network_config(True, '192.168.0.50', 24, '192.168.0.1') == 'ok'
    args = nm['modify_args']
    assert args[args.index('ipv4.method') + 1] == 'manual'
    assert args[args.index('ipv4.addresses') + 1] == '192.168.0.50/24'
    assert args[args.index('ipv4.gateway') + 1] == '192.168.0.1'
    assert args[args.index('ipv4.dns') + 1] == '192.168.0.1'  # defaults to the gateway


@pytest.mark.parametrize('ip, prefix, gateway', [
    ('192.168.0.50', 24, '10.0.0.1'),        # gateway outside the subnet
    ('192.168.0.50', 24, '192.168.0.50'),    # gateway equals the address
    ('192.168.0.0', 24, '192.168.0.1'),      # network address
    ('192.168.0.255', 24, '192.168.0.1'),    # broadcast address
    ('192.168.0.50', 31, '192.168.0.1'),     # prefix out of range
    ('not-an-ip', 24, '192.168.0.1'),
])
def test_invalid_static_settings_are_rejected_without_touching_the_connection(
        hostif_linux, nm, ip, prefix, gateway):
    nm['show'] = show()
    answer = hostif_linux.set_network_config(True, ip, prefix, gateway)
    assert 'error' in answer
    assert nm['modify_args'] is None
    assert nm['reconnects'] == 0


def test_nmcli_failure_is_reported_and_no_reconnect_happens(hostif_linux, nm):
    nm['show'] = show()
    nm['modify_result'] = result(returncode=1, stderr='permission denied')
    answer = hostif_linux.set_network_config(False)
    assert 'permission denied' in answer['error']['message']
    assert nm['reconnects'] == 0
