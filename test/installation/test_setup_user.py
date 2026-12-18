import importlib.util
import importlib.machinery
import os
import pwd
import shutil
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / 'packaging' / 'deb' / 'files' / 'phoniebox-setup-user'


def load_module():
    loader = importlib.machinery.SourceFileLoader('phoniebox_setup_user', str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture
def setup(tmp_path, monkeypatch):
    module = load_module()
    install = tmp_path / 'opt' / 'phoniebox'
    shutil.copytree(ROOT / 'resources' / 'default-settings',
                    install / 'resources' / 'default-settings')
    home = tmp_path / 'home' / 'pi'
    home.mkdir(parents=True)
    me = pwd.getpwuid(os.getuid())
    user = types.SimpleNamespace(pw_name=me.pw_name, pw_dir=str(home),
                                 pw_uid=me.pw_uid, pw_gid=me.pw_gid)
    calls = []

    def fake_run(*cmd, user=None, check=True, env=None):
        calls.append({'cmd': cmd, 'user': user, 'env': env})
        out = ''
        if 'is-system-running' in cmd:
            out = 'running'
        elif 'is-active' in cmd:
            out = 'active'
        return types.SimpleNamespace(returncode=0, stdout=out, stderr='')

    monkeypatch.setattr(module, 'INSTALL_PATH', install)
    monkeypatch.setattr(module, 'NGINX_SITE', tmp_path / 'nginx-default')
    monkeypatch.setattr(module, 'IPV6_DISABLE_FILE', tmp_path / 'disable_ipv6')
    monkeypatch.setattr(module, 'run', fake_run)
    return types.SimpleNamespace(module=module, install=install, home=home,
                                 user=user, calls=calls, tmp=tmp_path)


def commands(setup):
    return [' '.join(call['cmd']) for call in setup.calls]


def test_pick_user_prefers_argument_then_sudo_user_and_never_root(setup):
    me = pwd.getpwuid(os.getuid()).pw_name
    pick = setup.module.pick_user
    assert pick([me], {}).pw_name == me
    assert pick([], {'SUDO_USER': me}).pw_name == me
    assert pick([], {'PHONIEBOX_USER': me}).pw_name == me
    assert pick([], {'SUDO_USER': 'root'}) is None
    assert pick(['no-such-user-xyz'], {}) is None


def test_main_without_a_user_does_nothing_and_succeeds(setup, capsys):
    assert setup.module.main([], {'SUDO_USER': 'root'}) == 0
    assert 'setup-user USER' in capsys.readouterr().out
    assert setup.calls == []


def test_prepare_state_creates_directories_and_links_shared(setup):
    shared = setup.module.prepare_state(setup.user)

    assert shared == setup.home / '.local' / 'share' / 'phoniebox' / 'shared'
    for name in ('audiofolders', 'logs', 'playlists', 'settings'):
        assert (shared / name).is_dir()
    assert (setup.install / 'shared').is_symlink()
    assert (setup.install / 'shared').resolve() == shared.resolve()


def test_prepare_state_is_idempotent_and_keeps_existing_files(setup):
    shared = setup.module.prepare_state(setup.user)
    (shared / 'audiofolders' / 'song.mp3').write_text('x')

    setup.module.prepare_state(setup.user)

    assert (shared / 'audiofolders' / 'song.mp3').read_text() == 'x'


def test_prepare_state_replaces_empty_dir_but_refuses_populated_one(setup):
    shared_dir = setup.install / 'shared'
    shared_dir.mkdir()
    setup.module.prepare_state(setup.user)
    assert shared_dir.is_symlink()

    shared_dir.unlink()
    shared_dir.mkdir()
    (shared_dir / 'keep').write_text('data')
    with pytest.raises(setup.module.SetupError, match='non-empty'):
        setup.module.prepare_state(setup.user)
    assert (shared_dir / 'keep').read_text() == 'data'


def test_prepare_state_repoints_stale_symlink(setup):
    (setup.install / 'shared').symlink_to(setup.tmp / 'elsewhere')
    shared = setup.module.prepare_state(setup.user)
    assert (setup.install / 'shared').resolve() == shared.resolve()


def test_mpd_conf_points_at_user_media_and_playlists(setup):
    shared = setup.module.prepare_state(setup.user)
    setup.module.setup_mpd(setup.user, shared)

    conf = (setup.home / '.config' / 'mpd' / 'mpd.conf').read_text()
    assert f'music_directory "{shared / "audiofolders"}"' in conf
    assert f'playlist_directory "{shared / "playlists"}"' in conf
    assert '%%' not in conf.replace('%%JUKEBOX_ALSA_MIXER_CONTROL%%', '')
    assert 'systemctl disable --now mpd.socket mpd.service' in commands(setup)


def test_existing_mpd_conf_keeps_user_settings_but_repoints_media_paths(setup):
    shared = setup.module.prepare_state(setup.user)
    conf = setup.home / '.config' / 'mpd' / 'mpd.conf'
    conf.parent.mkdir(parents=True)
    original = (
        '# mine\n'
        'music_directory "/home/pi/RPi-Jukebox-RFID/shared/audiofolders"\n'
        'playlist_directory   "/home/pi/RPi-Jukebox-RFID/shared/playlists"\n'
        'bind_to_address "any"\n'
        '#music_directory "/commented/out"\n')
    conf.write_text(original)

    setup.module.setup_mpd(setup.user, shared)

    text = conf.read_text()
    assert f'music_directory "{shared / "audiofolders"}"' in text
    assert f'playlist_directory   "{shared / "playlists"}"' in text
    assert '# mine' in text and 'bind_to_address "any"' in text
    assert '#music_directory "/commented/out"' in text
    backup = conf.with_name('mpd.conf.before-phoniebox-package')
    assert backup.read_text() == original


def test_mpd_conf_with_correct_paths_is_left_untouched(setup):
    shared = setup.module.prepare_state(setup.user)
    conf = setup.home / '.config' / 'mpd' / 'mpd.conf'
    conf.parent.mkdir(parents=True)
    text = (f'music_directory "{shared / "audiofolders"}"\n'
            f'playlist_directory "{shared / "playlists"}"\n')
    conf.write_text(text)

    setup.module.setup_mpd(setup.user, shared)

    assert conf.read_text() == text
    assert not conf.with_name('mpd.conf.before-phoniebox-package').exists()


def test_mpd_backup_is_never_overwritten_by_later_runs(setup):
    shared = setup.module.prepare_state(setup.user)
    conf = setup.home / '.config' / 'mpd' / 'mpd.conf'
    conf.parent.mkdir(parents=True)
    conf.write_text('music_directory "/old/a"\n')
    setup.module.setup_mpd(setup.user, shared)
    conf.write_text('music_directory "/old/b"\n')

    setup.module.setup_mpd(setup.user, shared)

    backup = conf.with_name('mpd.conf.before-phoniebox-package')
    assert backup.read_text() == 'music_directory "/old/a"\n'


def test_nginx_config_uses_install_path_and_keeps_ipv6_when_available(setup):
    text = setup.module.render_nginx(ipv6=True)
    assert '%%' not in text
    assert f'root {setup.install}/src/webapp/build;' in text
    assert 'listen [::]:80' in text


def test_nginx_config_drops_ipv6_listener_when_unavailable(setup):
    text = setup.module.render_nginx(ipv6=False)
    assert 'listen [::]:80' not in text
    assert 'listen 80' in text


@pytest.mark.parametrize('content, expected', [
    ('1\n', False), ('0\n', True), (None, True),
])
def test_ipv6_detection(setup, content, expected):
    if content is not None:
        setup.module.IPV6_DISABLE_FILE.write_text(content)
    assert setup.module.ipv6_available() is expected


def test_setup_nginx_installs_site_and_restarts_service(setup):
    setup.module.setup_nginx(setup.user)

    assert setup.module.NGINX_SITE.exists()
    assert commands(setup) == ['nginx -t', 'systemctl enable nginx.service',
                               'systemctl restart nginx.service']
    assert setup.home.stat().st_mode & 0o001


def test_invalid_nginx_config_is_rolled_back(setup):
    setup.module.NGINX_SITE.write_text('# previous\n')

    def failing(*cmd, **kwargs):
        raise setup.module.SetupError('nginx -t failed')
    setup.module.run = failing

    with pytest.raises(setup.module.SetupError):
        setup.module.setup_nginx(setup.user)

    assert setup.module.NGINX_SITE.read_text() == '# previous\n'


def test_python_environment_is_created_as_the_user_with_locked_sync(setup):
    python = setup.module.sync_python(setup.user)

    assert python == setup.install / '.venv' / 'bin' / 'python'
    assert all(call['user'] is setup.user for call in setup.calls)
    cmds = commands(setup)
    assert any('-m venv --system-site-packages' in c for c in cmds)
    assert any('pip install --no-deps uv==' in c for c in cmds)
    sync = next(c for c in setup.calls if 'sync' in c['cmd'])
    assert '--locked' in sync['cmd']
    assert sync['env'] == {'UV_PROJECT_ENVIRONMENT': str(setup.install / '.venv')}


def test_existing_environment_is_upgraded_not_recreated(setup):
    (setup.install / '.venv').mkdir(parents=True)
    setup.module.sync_python(setup.user)
    assert any('-m venv --upgrade' in c for c in commands(setup))


def make_systemctl(setup, manager_states, active=True):
    """Fake run(): the user manager reports `manager_states` one by one"""
    states = iter(manager_states)

    def fake_run(*cmd, user=None, check=True, env=None):
        setup.calls.append({'cmd': cmd, 'user': user, 'env': env})
        out = ''
        if 'is-system-running' in cmd:
            out = next(states, manager_states[-1])
        elif 'is-active' in cmd:
            out = 'active' if active else 'failed'
        return types.SimpleNamespace(returncode=0, stdout=out + '\n', stderr='')
    setup.module.run = fake_run


def test_services_are_enabled_globally_with_linger_and_started(setup):
    make_systemctl(setup, ['running'])

    status = setup.module.setup_services(setup.user, sleep=lambda s: None)

    cmds = commands(setup)
    assert ('systemctl --global enable mpd.socket mpd.service '
            'jukebox-daemon.service') in cmds
    assert f'loginctl enable-linger {setup.user.pw_name}' in cmds
    user_cmds = [c.split('--user ', 1)[1] for c in cmds if '--user ' in c]
    ordered = [c for c in user_cmds if c.split()[0] in ('stop', 'start')]
    assert ordered == [
        'stop jukebox-daemon.service mpd.service mpd.socket',
        'start mpd.socket',
        'start jukebox-daemon.service',
    ]
    assert status == {'mpd.socket': True, 'jukebox-daemon.service': True}


def test_setup_waits_for_the_user_manager_before_starting(setup):
    make_systemctl(setup, ['offline', 'starting', 'running'])
    sleeps = []

    setup.module.setup_services(setup.user, sleep=sleeps.append)

    assert len(sleeps) == 2
    cmds = commands(setup)
    last_wait = max(i for i, c in enumerate(cmds) if 'is-system-running' in c)
    restart = next(i for i, c in enumerate(cmds) if ' start mpd.socket' in c)
    assert last_wait < restart


def test_setup_gives_up_cleanly_when_the_user_manager_never_starts(setup):
    make_systemctl(setup, ['offline'])

    status = setup.module.setup_services(setup.user, sleep=lambda s: None)

    assert status == {}
    assert not any(' start ' in c or ' stop ' in c for c in commands(setup))


def test_main_warns_when_a_service_is_not_running(setup, capsys):
    setup.module.pick_user = lambda argv, environ: setup.user
    setup.module.setup_services = lambda user: {
        'mpd.socket': True, 'jukebox-daemon.service': False}
    setup.module.unit_diagnostics = lambda user, unit: [
        f'Active: failed ({unit})', 'Main process exited, code=exited, status=1']
    setup.module.access_urls = lambda: []

    setup.module.main([], {})

    out = capsys.readouterr().out
    assert 'not running: jukebox-daemon.service' in out
    assert 'Active: failed (jukebox-daemon.service)' in out
    assert 'status=1' in out
    # The user has no per-user journal; the hint must use the system journal.
    assert 'sudo journalctl _SYSTEMD_USER_UNIT=jukebox-daemon.service' in out
    assert 'journalctl --user' not in out


def test_unit_diagnostics_returns_the_trimmed_status_lines(setup):
    setup.module.run = lambda *cmd, **kw: types.SimpleNamespace(
        returncode=3, stderr='',
        stdout='● jukebox-daemon.service\n\n   Active: failed\n   Process: 1 (code=exited)\n')

    assert setup.module.unit_diagnostics(setup.user, 'jukebox-daemon.service') == [
        '● jukebox-daemon.service', 'Active: failed'.rjust(len('   Active: failed')),
        '   Process: 1 (code=exited)']


def test_settings_migration_runs_as_user_with_backup_dir(setup):
    shared = setup.home / 'shared'
    setup.module.migrate_settings(setup.user, Path('/venv/python'), shared)
    call = setup.calls[0]
    assert call['user'] is setup.user
    assert '--settings-dir' in call['cmd']
    assert str(shared / 'settings') in call['cmd']
    assert any('settings-backups' in part for part in call['cmd'])


def test_main_runs_all_steps_in_order(setup):
    me = setup.user.pw_name
    # Real pwd lookup differs from the fake home: patch the lookup.
    setup.module.pick_user = lambda argv, environ: setup.user

    assert setup.module.main([me], {}) == 0

    cmds = commands(setup)
    order = [next(i for i, c in enumerate(cmds) if marker in c) for marker in (
        'venv', 'migrate_settings', 'disable --now mpd', 'nginx -t',
        '--global enable')]
    assert order == sorted(order)


def test_access_urls_lists_hostname_and_ipv4_addresses(setup):
    def fake_run(*cmd, **kwargs):
        out = {'hostname': 'phoniebox\n',
               'hostname -I': '192.168.1.20 fe80::1 10.0.0.5 \n'}[' '.join(cmd)]
        return types.SimpleNamespace(returncode=0, stdout=out, stderr='')
    setup.module.run = fake_run

    assert setup.module.access_urls() == [
        'http://phoniebox.local', 'http://192.168.1.20', 'http://10.0.0.5']


def test_access_urls_is_empty_without_network(setup):
    setup.module.run = lambda *cmd, **kwargs: types.SimpleNamespace(
        returncode=1, stdout='', stderr='')
    assert setup.module.access_urls() == []


def test_main_prints_where_to_open_the_web_app(setup, capsys):
    setup.module.pick_user = lambda argv, environ: setup.user
    setup.module.access_urls = lambda: ['http://phoniebox.local', 'http://192.168.1.20']

    setup.module.main([], {})

    out = capsys.readouterr().out
    assert 'Open the Web App' in out
    assert '  http://phoniebox.local' in out
    assert '  http://192.168.1.20' in out


def test_existing_settings_are_marked_before_migration_adds_defaults(setup):
    shared = setup.module.prepare_state(setup.user)
    setup.module.mark_existing_install(setup.user, shared)
    assert not (shared / 'settings' / '.existing-install').exists()

    (shared / 'settings' / 'jukebox.yaml').write_text('modules: {}\n')
    setup.module.mark_existing_install(setup.user, shared)
    assert (shared / 'settings' / '.existing-install').exists()


def test_main_marks_existing_install_before_migrating(setup):
    shared = setup.module.prepare_state(setup.user)
    (shared / 'settings' / 'jukebox.yaml').write_text('x: 1\n')
    setup.module.pick_user = lambda argv, environ: setup.user
    setup.module.access_urls = lambda: []
    seen = {}
    real_migrate = setup.module.migrate_settings
    setup.module.migrate_settings = lambda *a: seen.update(
        marked=(shared / 'settings' / '.existing-install').exists()) or real_migrate(*a)

    setup.module.main([], {})

    assert seen['marked'] is True


@pytest.mark.parametrize('model', [
    'Raspberry Pi Zero 2 W Rev 1.0',
    'Raspberry Pi 3 Model B Plus Rev 1.3',
    'Raspberry Pi 4 Model B Rev 1.5',
    'Raspberry Pi 5 Model B Rev 1.0',
    'Raspberry Pi 400 Rev 1.0',
    'Raspberry Pi Compute Module 4 Rev 1.1',
])
@pytest.mark.parametrize('codename', ['bookworm', 'trixie'])
def test_supported_boards_and_releases_give_no_warnings(setup, model, codename):
    info = {'model': model, 'codename': codename, 'machine': 'aarch64'}
    assert setup.module.platform_warnings(info) == []


def test_unsupported_platforms_only_warn(setup):
    warn = setup.module.platform_warnings
    assert any('64-bit' in w for w in warn(
        {'model': 'Raspberry Pi 4 Model B', 'codename': 'bookworm', 'machine': 'armv7l'}))
    assert any('No Raspberry Pi' in w for w in warn(
        {'model': '', 'codename': 'trixie', 'machine': 'x86_64'}))
    assert any('not a tested board' in w for w in warn(
        {'model': 'Raspberry Pi 2 Model B', 'codename': 'bookworm', 'machine': 'aarch64'}))
    assert any('bullseye' in w for w in warn(
        {'model': 'Raspberry Pi 4 Model B', 'codename': 'bullseye', 'machine': 'aarch64'}))


def test_platform_is_read_from_device_tree_and_os_release(setup):
    model = setup.tmp / 'model'
    model.write_bytes(b'Raspberry Pi 5 Model B Rev 1.0\0')
    os_release = setup.tmp / 'os-release'
    os_release.write_text('NAME="Debian GNU/Linux"\nVERSION_CODENAME=trixie\n')
    setup.module.DEVICE_TREE_MODEL = model
    setup.module.OS_RELEASE = os_release

    info = setup.module.detect_platform()

    assert info['model'] == 'Raspberry Pi 5 Model B Rev 1.0'
    assert info['codename'] == 'trixie'


def test_missing_platform_files_are_tolerated(setup):
    setup.module.DEVICE_TREE_MODEL = setup.tmp / 'missing-model'
    setup.module.OS_RELEASE = setup.tmp / 'missing-os-release'
    info = setup.module.detect_platform()
    assert info['model'] == '' and info['codename'] == ''


def test_main_logs_the_platform_and_warns_without_failing(setup, capsys):
    setup.module.pick_user = lambda argv, environ: setup.user
    setup.module.access_urls = lambda: []
    setup.module.detect_platform = lambda: {
        'model': 'Raspberry Pi 2 Model B', 'codename': 'bullseye', 'machine': 'armv7l'}

    assert setup.module.main([], {}) == 0

    out = capsys.readouterr().out
    assert 'Detected Raspberry Pi 2 Model B on Debian bullseye (armv7l)' in out
    assert out.count('WARNING:') >= 3


def test_nginx_config_makes_browsers_revalidate_translations(setup):
    text = setup.module.render_nginx(ipv6=True)
    block = text.split('location /locales/', 1)[1].split('}', 1)[0]
    assert 'Cache-Control "no-cache"' in block


def test_hardware_groups_are_added_when_they_exist(setup):
    def fake_run(*cmd, user=None, check=True, env=None):
        setup.calls.append({'cmd': cmd, 'user': user, 'env': env})
        code = 0 if cmd[:3] != ('getent', 'group', 'i2c') else 2
        return types.SimpleNamespace(returncode=code, stdout='', stderr='')
    setup.module.run = fake_run

    setup.module.ensure_hardware_groups(setup.user)

    cmds = commands(setup)
    me = setup.user.pw_name
    assert f'usermod -aG spi {me}' in cmds
    assert f'usermod -aG gpio {me}' in cmds
    assert f'usermod -aG dialout {me}' in cmds
    assert f'usermod -aG i2c {me}' not in cmds


def test_setup_nginx_leaves_an_up_to_date_site_alone(setup):
    setup.module.setup_nginx(setup.user)
    setup.calls.clear()
    before = setup.module.NGINX_SITE.stat().st_mtime_ns

    setup.module.setup_nginx(setup.user)

    assert setup.module.NGINX_SITE.stat().st_mtime_ns == before
    assert not setup.module.NGINX_SITE.with_name(setup.module.NGINX_SITE.name + '.before-phoniebox-package').exists()
    assert commands(setup) == ['nginx -t', 'systemctl enable nginx.service',
                               'systemctl start nginx.service']


def test_setup_nginx_backs_up_a_foreign_site_only_once(setup):
    site = setup.module.NGINX_SITE
    site.write_text('# foreign\n')
    setup.module.setup_nginx(setup.user)
    backup = site.with_name(site.name + '.before-phoniebox-package')
    assert backup.read_text() == '# foreign\n'

    site.write_text('# edited again\n')
    setup.module.setup_nginx(setup.user)
    assert backup.read_text() == '# foreign\n'
