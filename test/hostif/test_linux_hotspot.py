import importlib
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


@pytest.fixture
def helper_calls(hostif_linux, monkeypatch):
    calls = []

    def fake_apply_settings(*args, stdin=None):
        calls.append((args, stdin))
        return {'enabled': True}

    monkeypatch.setattr(hostif_linux, '_apply_settings', fake_apply_settings)
    return calls


def test_get_hotspot_status_asks_the_helper(hostif_linux, helper_calls):
    assert hostif_linux.get_hotspot_status() == {'enabled': True}
    assert helper_calls == [(('hotspot', 'status'), None)]


def test_enabling_passes_name_and_password_through_stdin_only(hostif_linux, helper_calls):
    hostif_linux.set_hotspot(True, ssid='My Box', password='secret-pass1')

    assert helper_calls == [(('hotspot', 'enable'), 'My Box\nsecret-pass1\n')]


def test_disabling_needs_no_credentials(hostif_linux, helper_calls):
    hostif_linux.set_hotspot(False)

    assert helper_calls == [(('hotspot', 'disable'), None)]


@pytest.mark.parametrize('ssid, password', [(None, 'secret-pass1'), ('Box', None), (None, None), (1, 2)])
def test_enabling_without_credentials_is_rejected(hostif_linux, helper_calls, ssid, password):
    with pytest.raises(ValueError):
        hostif_linux.set_hotspot(True, ssid=ssid, password=password)

    assert helper_calls == []


def test_wifi_networks_are_read_through_the_helper(hostif_linux, helper_calls):
    hostif_linux.get_wifi_networks()
    hostif_linux.scan_wifi_networks()

    assert helper_calls == [(('wifi', 'list'), None), (('wifi', 'scan'), None)]


def test_add_wifi_network_sends_secrets_on_stdin(hostif_linux, helper_calls):
    hostif_linux.add_wifi_network('Home', 'secret-pass1', hidden=True)
    hostif_linux.add_wifi_network('Cafe')

    assert helper_calls == [(('wifi', 'add'), 'Home\nsecret-pass1\n1\n'),
                            (('wifi', 'add'), 'Cafe\n\n0\n')]


@pytest.mark.parametrize('ssid, password', [('a\nb', ''), ('ok', 'x\ny'), (None, ''), ('ok', 5)])
def test_add_wifi_network_rejects_invalid_input(hostif_linux, helper_calls, ssid, password):
    with pytest.raises(ValueError):
        hostif_linux.add_wifi_network(ssid, password)
    assert helper_calls == []


def test_remove_and_connect_pass_the_uuid_on_stdin(hostif_linux, helper_calls):
    hostif_linux.remove_wifi_network(' 11111111-1111-1111-1111-111111111111 ')
    hostif_linux.connect_wifi_network('22222222-2222-2222-2222-222222222222')

    assert helper_calls == [(('wifi', 'remove'), '11111111-1111-1111-1111-111111111111\n'),
                            (('wifi', 'connect'), '22222222-2222-2222-2222-222222222222\n')]
    with pytest.raises(ValueError):
        hostif_linux.remove_wifi_network(None)
