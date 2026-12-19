import subprocess
from types import SimpleNamespace

import pytest

from components.player.backends import spotify as spotify_backend
from components.player.backends.spotify import SpotifyPlayer
from components.player.spotify import SpotifyError


class FakeTimer:
    def __init__(self, name, interval, callback):
        self.timer_thread = None

    def start(self):
        pass

    def close(self):
        pass


class DeviceApi:
    """Device list that only contains Phoniebox after `appears_after` lookups"""

    def __init__(self, appears_after=0, other_devices=()):
        self.lookups = 0
        self.appears_after = appears_after
        self.other_devices = list(other_devices)
        self.calls = []

    def get(self, path, params=None):
        assert path == '/me/player/devices'
        self.lookups += 1
        devices = list(self.other_devices)
        if self.appears_after is not None and self.lookups > self.appears_after:
            devices.append({'id': 'device-id', 'name': 'Phoniebox', 'is_active': True})
        return {'devices': devices}

    def put(self, path, params=None, json_body=None):
        self.calls.append(('PUT', path, params, json_body))


@pytest.fixture
def clock(monkeypatch):
    """A fake monotonic clock that `sleep` advances"""
    state = {'now': 1000.0, 'restarts': 0, 'restart_ok': True}
    monkeypatch.setattr(spotify_backend.time, 'monotonic', lambda: state['now'])
    monkeypatch.setattr(spotify_backend.time, 'sleep',
                        lambda seconds: state.__setitem__('now', state['now'] + seconds))

    def fake_restart():
        state['restarts'] += 1
        return state['restart_ok']

    monkeypatch.setattr(spotify_backend, 'restart_librespot', fake_restart)
    return state


def make_player(monkeypatch, api):
    monkeypatch.setattr(spotify_backend.multitimer, 'GenericEndlessTimerClass', FakeTimer)
    service = SimpleNamespace(api=api, catalog=SimpleNamespace(), device_name='Phoniebox',
                              oauth=SimpleNamespace(connected=True))
    return SpotifyPlayer(service)


def test_present_device_is_used_without_restarting_librespot(monkeypatch, clock):
    player = make_player(monkeypatch, DeviceApi(appears_after=0))

    assert player._ensure_device() == ('device-id', False)
    assert clock['restarts'] == 0


def test_missing_device_triggers_one_restart_and_is_used_once_it_reappears(monkeypatch, clock):
    # Lookups: #1 initial miss, #2 and #3 right after the restart, #4 finds it.
    api = DeviceApi(appears_after=3, other_devices=[{'id': 'x', 'name': 'Home Assistant'}])
    player = make_player(monkeypatch, api)

    assert player._ensure_device() == ('device-id', False)

    assert clock['restarts'] == 1
    assert api.lookups == 4


def test_gives_up_with_the_usual_error_when_the_device_never_returns(monkeypatch, clock):
    api = DeviceApi(appears_after=None)
    player = make_player(monkeypatch, api)

    with pytest.raises(SpotifyError) as error:
        player._ensure_device()

    assert error.value.code == 'spotify_device_unavailable'
    assert clock['restarts'] == 1
    # Bounded: it polls for DEVICE_RECOVERY_WAIT seconds, not forever.
    assert api.lookups <= 2 + spotify_backend.DEVICE_RECOVERY_WAIT / spotify_backend.DEVICE_RECOVERY_POLL


def test_failed_restart_does_not_wait_for_the_device(monkeypatch, clock):
    clock['restart_ok'] = False
    api = DeviceApi(appears_after=None)
    player = make_player(monkeypatch, api)

    with pytest.raises(SpotifyError):
        player._ensure_device()

    assert api.lookups == 1
    assert clock['now'] == 1000.0  # nothing was waited for


def test_restarts_are_rate_limited(monkeypatch, clock):
    api = DeviceApi(appears_after=None)
    player = make_player(monkeypatch, api)

    with pytest.raises(SpotifyError):
        player._ensure_device()
    with pytest.raises(SpotifyError):
        player._ensure_device()  # immediately again: no second restart
    assert clock['restarts'] == 1

    clock['now'] += spotify_backend.DEVICE_RECOVERY_COOLDOWN + 1
    with pytest.raises(SpotifyError):
        player._ensure_device()
    assert clock['restarts'] == 2


def test_playback_start_recovers_the_device_before_playing(monkeypatch, clock):
    api = DeviceApi(appears_after=2)
    player = make_player(monkeypatch, api)

    player._start_playback()

    assert clock['restarts'] == 1
    assert ('PUT', '/me/player/play', {'device_id': 'device-id'}, None) in api.calls


def test_restart_librespot_uses_the_user_service(monkeypatch):
    seen = {}

    def fake_run(cmd, **kwargs):
        seen['cmd'] = cmd
        return subprocess.CompletedProcess(cmd, 0, '', '')

    monkeypatch.setattr(spotify_backend.subprocess, 'run', fake_run)

    assert spotify_backend.restart_librespot() is True
    assert seen['cmd'] == ['systemctl', '--user', 'restart', 'librespot.service']


@pytest.mark.parametrize('outcome', [
    subprocess.CompletedProcess([], 5, '', 'Unit not found'),
    FileNotFoundError('systemctl'),
    subprocess.TimeoutExpired('systemctl', 30),
])
def test_restart_librespot_reports_failure_instead_of_raising(monkeypatch, outcome):
    def fake_run(cmd, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(spotify_backend.subprocess, 'run', fake_run)

    assert spotify_backend.restart_librespot() is False


class StuckApi(DeviceApi):
    """Spotify answers play with 502 until the device was re-registered"""

    def __init__(self, clock, fixed_after_restart=True):
        super().__init__(appears_after=0)
        self.clock = clock
        self.fixed_after_restart = fixed_after_restart

    def put(self, path, params=None, json_body=None):
        super().put(path, params, json_body)
        if path == '/me/player/play' and not (
                self.fixed_after_restart and self.clock['restarts'] > 0):
            raise SpotifyError('Bad gateway.', status=502)


def test_stuck_spotify_session_is_cleared_by_reregistering_the_device(monkeypatch, clock):
    api = StuckApi(clock)
    player = make_player(monkeypatch, api)

    player._start_playback({'context_uri': 'spotify:playlist:x'})

    assert clock['restarts'] == 1
    plays = [c for c in api.calls if c[1] == '/me/player/play']
    assert len(plays) == 2
    assert ('PUT', '/me/player', None,
            {'device_ids': ['device-id'], 'play': False}) in api.calls


def test_still_failing_session_gives_an_actionable_error(monkeypatch, clock):
    api = StuckApi(clock, fixed_after_restart=False)
    player = make_player(monkeypatch, api)

    with pytest.raises(SpotifyError) as error:
        player._start_playback()

    assert error.value.code == 'spotify_session_stuck'
    assert 'press pause once' in str(error.value)


def test_client_errors_are_not_retried_by_restarting(monkeypatch, clock):
    class Api(DeviceApi):
        def put(self, path, params=None, json_body=None):
            if path == '/me/player/play':
                raise SpotifyError('Forbidden', status=403)

    player = make_player(monkeypatch, Api(appears_after=0))

    with pytest.raises(SpotifyError):
        player._start_playback()
    assert clock['restarts'] == 0


def test_exit_pauses_spotify_so_no_session_is_left_behind(monkeypatch, clock):
    api = DeviceApi(appears_after=0)
    player = make_player(monkeypatch, api)
    player._device_id = 'device-id'

    player.exit()

    assert ('PUT', '/me/player/pause', {'device_id': 'device-id'}, None) in api.calls


def test_exit_survives_a_failing_pause(monkeypatch, clock):
    class Api(DeviceApi):
        def put(self, path, params=None, json_body=None):
            raise SpotifyError('Bad gateway.', status=502)

    player = make_player(monkeypatch, Api(appears_after=0))
    player._device_id = 'device-id'

    player.exit()
