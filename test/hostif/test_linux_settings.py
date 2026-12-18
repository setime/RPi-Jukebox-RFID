import importlib
import json
import subprocess
import sys
from unittest.mock import MagicMock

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


def completed(stdout='', returncode=0, stderr=''):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


@pytest.fixture
def helper(hostif_linux, monkeypatch):
    """Replace subprocess.run; record the calls and answer with `reply`."""
    state = {'reply': completed(json.dumps({'result': {}})), 'calls': []}

    def fake_run(cmd, **kwargs):
        state['calls'].append((cmd, kwargs))
        return state['reply']

    monkeypatch.setattr(hostif_linux.subprocess, 'run', fake_run)
    return state


def test_helper_is_called_through_non_interactive_sudo(hostif_linux, helper):
    helper['reply'] = completed(json.dumps({'result': {'enabled': True}}))

    assert hostif_linux.get_samba_status() == {'enabled': True}

    cmd, _ = helper['calls'][0]
    assert cmd == ['sudo', '-n', '/usr/lib/phoniebox/apply-settings', 'samba', 'status']


def test_helper_errors_become_exceptions(hostif_linux, helper):
    helper['reply'] = completed(json.dumps({'error': 'Password must be 8-128'}), 2)
    with pytest.raises(RuntimeError, match='Password must be'):
        hostif_linux.set_samba(True, 'x')


def test_missing_helper_is_reported_without_leaking_output(hostif_linux, helper):
    helper['reply'] = completed('', 1, 'sudo: a password is required')
    with pytest.raises(RuntimeError, match='not available'):
        hostif_linux.get_samba_status()


def test_enable_samba_sends_password_on_stdin_only(hostif_linux, helper):
    hostif_linux.set_samba(True, 'long-enough-1')

    cmd, kwargs = helper['calls'][0]
    assert cmd[-2:] == ['samba', 'enable']
    assert 'long-enough-1' not in ' '.join(cmd)
    assert kwargs['input'] == 'long-enough-1\n\n'


def test_enable_samba_passes_username_on_stdin(hostif_linux, helper):
    hostif_linux.set_samba(True, 'long-enough-1', 'music')
    assert helper['calls'][0][1]['input'] == 'long-enough-1\nmusic\n'


def test_enable_samba_requires_a_password(hostif_linux, helper):
    for password in (None, 123):
        with pytest.raises(ValueError):
            hostif_linux.set_samba(True, password)
    assert helper['calls'] == []


def test_disable_samba_does_not_need_a_password(hostif_linux, helper):
    hostif_linux.set_samba(False)
    assert helper['calls'][0][0][-2:] == ['samba', 'disable']


def test_hostname_round_trip(hostif_linux, helper):
    helper['reply'] = completed(json.dumps({'result': {'hostname': 'phoniebox'}}))
    assert hostif_linux.get_hostname() == 'phoniebox'
    assert hostif_linux.set_hostname('phoniebox') == 'phoniebox'

    cmd, kwargs = helper['calls'][1]
    assert cmd[-2:] == ['hostname', 'set']
    assert kwargs['input'] == 'phoniebox\n'


def test_hostname_must_be_a_string(hostif_linux, helper):
    with pytest.raises(ValueError):
        hostif_linux.set_hostname(None)


def test_setup_state_defaults_to_not_done_and_not_existing(hostif_linux, monkeypatch):
    monkeypatch.setattr(hostif_linux.cfg, 'getn', lambda *keys, default=None: default)
    monkeypatch.setattr(hostif_linux.cfg, '_loaded_from', '/nonexistent/jukebox.yaml',
                        raising=False)
    assert hostif_linux.get_setup_state() == {'done': False, 'existing': False}


def test_setup_state_reports_a_preexisting_installation(hostif_linux, monkeypatch, tmp_path):
    (tmp_path / '.existing-install').touch()
    monkeypatch.setattr(hostif_linux.cfg, 'getn', lambda *keys, default=None: default)
    monkeypatch.setattr(hostif_linux.cfg, '_loaded_from', str(tmp_path / 'jukebox.yaml'),
                        raising=False)
    assert hostif_linux.get_setup_state() == {'done': False, 'existing': True}


def test_complete_setup_persists_the_flag(hostif_linux, monkeypatch):
    setn = MagicMock()
    save = MagicMock()
    monkeypatch.setattr(hostif_linux.cfg, 'setn', setn)
    monkeypatch.setattr(hostif_linux.cfg, 'save', save)

    assert hostif_linux.complete_setup() == {'done': True}

    setn.assert_called_once_with('setup', 'done', value=True)
    save.assert_called_once_with()


def test_setup_state_reads_the_saved_flag(hostif_linux, monkeypatch):
    monkeypatch.setattr(hostif_linux.cfg, 'getn', lambda *keys, default=None: True)
    assert hostif_linux.get_setup_state()['done'] is True
