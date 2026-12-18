import json
import os
import pwd
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
HELPER = ROOT / 'packaging' / 'deb' / 'files' / 'phoniebox-apply-settings'
SUDOERS = ROOT / 'packaging' / 'deb' / 'files' / 'sudoers'

# Fake system commands: log every call (with stdin) so tests can assert on them.
SHIM = r'''#!/bin/sh
{
  printf '%s' "$(basename "$0")"
  for a in "$@"; do printf ' %s' "$a"; done
  printf ' <<%s>>\n' "$(cat 2>/dev/null | tr '\n' '|')"
} >> "$SHIM_LOG"
case "$(basename "$0")" in
  hostname) cat "$SHIM_HOSTNAME_FILE" ;;
  systemctl) [ "$1" = is-active ] && echo "${SHIM_SMBD_ACTIVE:-inactive}" ;;
esac
name=$(basename "$0")
eval "code=\${SHIM_EXIT_FOR_$name:-0}"
exit "$code"
'''


@pytest.fixture
def sandbox(tmp_path):
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    for name in ('smbpasswd', 'systemctl', 'hostnamectl', 'hostname'):
        shim = bindir / name
        shim.write_text(SHIM)
        shim.chmod(shim.stat().st_mode | stat.S_IXUSR)
    shared = tmp_path / 'shared'
    shared.mkdir()
    (tmp_path / 'hostname').write_text('oldname\n')
    (tmp_path / 'hosts').write_text('127.0.0.1\tlocalhost\n127.0.1.1\toldname\n')
    (tmp_path / 'smb.conf').write_text('[global]\n  workgroup = WORKGROUP\n')
    user = pwd.getpwuid(os.getuid()).pw_name
    return {
        'tmp': tmp_path,
        'log': tmp_path / 'log',
        'user': user,
        'env': {
            **os.environ,
            'PATH': f'{bindir}:{os.environ["PATH"]}',
            'PHONIEBOX_HELPER_TEST': '1',
            'PHONIEBOX_SMB_CONF': str(tmp_path / 'smb.conf'),
            'PHONIEBOX_SMB_SHARE_CONF': str(tmp_path / 'phoniebox.conf'),
            'PHONIEBOX_SHARED_PATH': str(shared),
            'PHONIEBOX_HOSTS_FILE': str(tmp_path / 'hosts'),
            'SHIM_LOG': str(tmp_path / 'log'),
            'SHIM_HOSTNAME_FILE': str(tmp_path / 'hostname'),
            'SUDO_USER': user,
        },
    }


def call(sandbox, *args, stdin='', **env):
    result = subprocess.run(
        [sys.executable, str(HELPER), *args], input=stdin, capture_output=True,
        text=True, env={**sandbox['env'], **env}, check=False)
    return result, json.loads(result.stdout)


def calls(sandbox):
    log = sandbox['log']
    return log.read_text().splitlines() if log.exists() else []


def test_unknown_actions_are_rejected(sandbox):
    for args in (['bogus'], ['samba'], ['samba', 'enable', 'extra'],
                 ['samba', 'status; id'], ['hostname'], ['hostname', 'set', 'x'],
                 []):
        result, answer = call(sandbox, *args)
        assert result.returncode == 2
        assert answer == {'error': 'Unknown action.'}
    assert calls(sandbox) == []


def test_refuses_to_run_as_non_root_outside_tests(sandbox):
    env = {k: v for k, v in sandbox['env'].items() if k != 'PHONIEBOX_HELPER_TEST'}
    result = subprocess.run([sys.executable, str(HELPER), 'samba', 'status'],
                            capture_output=True, text=True, env=env, check=False)
    if os.geteuid() != 0:
        assert result.returncode == 1
        assert json.loads(result.stdout) == {'error': 'Must run as root.'}


@pytest.mark.parametrize('password', ['short', 'x' * 129, ''])
def test_samba_enable_rejects_bad_passwords(sandbox, password):
    result, answer = call(sandbox, 'samba', 'enable', stdin=password + '\n')
    assert result.returncode == 2
    assert 'Password must be' in answer['error']
    assert calls(sandbox) == []


@pytest.mark.parametrize('user', ['', 'root', 'no-such-user-xyz'])
def test_samba_enable_needs_a_real_sudo_user(sandbox, user):
    result, answer = call(sandbox, 'samba', 'enable', stdin='longenough1\n',
                          SUDO_USER=user)
    assert result.returncode == 2
    assert 'sudo' in answer['error'] or 'Unknown user' in answer['error']


def test_samba_enable_requires_existing_shared_folder(sandbox):
    result, answer = call(sandbox, 'samba', 'enable', stdin='longenough1\n',
                          PHONIEBOX_SHARED_PATH=str(sandbox['tmp'] / 'missing'))
    assert result.returncode == 2
    assert 'does not exist' in answer['error']


def test_samba_enable_writes_share_sets_password_and_starts_services(sandbox):
    result, answer = call(sandbox, 'samba', 'enable', stdin='long-enough-1\n')

    assert result.returncode == 0, result.stdout
    share = (sandbox['tmp'] / 'phoniebox.conf').read_text()
    assert '[phoniebox]' in share
    assert f'path={sandbox["tmp"] / "shared"}' in share
    assert f'force user={sandbox["user"]}' in share
    assert 'guest' in share and 'only guest=no' in share
    assert '0777' not in share
    smb = (sandbox['tmp'] / 'smb.conf').read_text()
    assert smb.count(f'include = {sandbox["tmp"] / "phoniebox.conf"}') == 1
    log = calls(sandbox)
    assert f'smbpasswd -s -a {sandbox["user"]} <<long-enough-1|long-enough-1|>>' in log
    assert any(line.startswith('systemctl enable --now smbd') for line in log)
    assert any(line.startswith('systemctl enable --now nmbd') for line in log)
    assert 'result' in answer


def test_samba_enable_is_idempotent_and_keeps_other_config(sandbox):
    for _ in range(2):
        result, _ = call(sandbox, 'samba', 'enable', stdin='long-enough-1\n')
        assert result.returncode == 0
    smb = (sandbox['tmp'] / 'smb.conf').read_text()
    assert smb.count('include =') == 1
    assert 'workgroup = WORKGROUP' in smb


def test_samba_enable_reports_a_failed_password_change(sandbox):
    result, answer = call(sandbox, 'samba', 'enable', stdin='long-enough-1\n',
                          SHIM_EXIT_FOR_smbpasswd='1')
    assert result.returncode == 2
    assert 'Samba password' in answer['error']
    assert not any(line.startswith('systemctl enable') for line in calls(sandbox))


def test_samba_disable_stops_both_services(sandbox):
    result, _ = call(sandbox, 'samba', 'disable')
    assert result.returncode == 0
    log = calls(sandbox)
    assert any(line.startswith('systemctl disable --now smbd') for line in log)
    assert any(line.startswith('systemctl disable --now nmbd') for line in log)


def test_samba_status_reflects_service_and_share(sandbox):
    result, answer = call(sandbox, 'samba', 'status')
    assert answer['result']['enabled'] is False
    (sandbox['tmp'] / 'phoniebox.conf').write_text('[phoniebox]\n')
    _, answer = call(sandbox, 'samba', 'status', SHIM_SMBD_ACTIVE='active')
    assert answer['result']['enabled'] is True


def test_hostname_get(sandbox):
    result, answer = call(sandbox, 'hostname', 'get')
    assert result.returncode == 0
    assert answer == {'result': {'hostname': 'oldname'}}


def test_hostname_set_updates_system_and_hosts_file(sandbox):
    result, answer = call(sandbox, 'hostname', 'set', stdin='  Kids-Room \n')

    assert result.returncode == 0, result.stdout
    assert answer['result'] == {'hostname': 'kids-room', 'previous': 'oldname'}
    assert 'hostnamectl set-hostname kids-room <<>>' in calls(sandbox)
    hosts = (sandbox['tmp'] / 'hosts').read_text()
    assert '127.0.1.1\tkids-room' in hosts
    assert 'oldname' not in hosts
    assert '127.0.0.1\tlocalhost' in hosts


@pytest.mark.parametrize('name', [
    '', '-a', 'a-', 'a b', 'a.b', 'a_b', 'a;reboot', 'a' * 64, 'ä', '$(id)',
])
def test_hostname_set_rejects_invalid_names(sandbox, name):
    result, answer = call(sandbox, 'hostname', 'set', stdin=name + '\n')
    assert result.returncode == 2
    assert 'Hostname' in answer['error']
    assert not any(line.startswith('hostnamectl') for line in calls(sandbox))


def test_sudoers_lists_exact_commands_without_wildcards():
    text = SUDOERS.read_text()
    assert '*' not in ''.join(
        line for line in text.splitlines() if not line.startswith('#'))
    for action in ('samba status', 'samba enable', 'samba disable',
                   'hostname get', 'hostname set'):
        assert f'/usr/lib/phoniebox/apply-settings {action}' in text


def test_every_dispatched_action_is_allowed_by_sudoers():
    """Guards against adding an action to the helper but not to sudoers."""
    source = HELPER.read_text()
    text = SUDOERS.read_text()
    for noun, verb in (('samba', 'status'), ('samba', 'enable'),
                       ('samba', 'disable'), ('hostname', 'get'),
                       ('hostname', 'set')):
        assert f"'{noun}'" in source and f"'{verb}'" in source
        assert f'apply-settings {noun} {verb}' in text


@pytest.fixture
def raspi(sandbox):
    shim = sandbox['tmp'] / 'bin' / 'raspi-config'
    shim.write_text('#!/bin/sh\n'
                    'echo "raspi-config $*" >> "$SHIM_LOG"\n'
                    'case "$2" in\n'
                    '  get_spi) echo 0 ;;\n'
                    '  get_i2c) echo 1 ;;\n'
                    '  get_serial_hw) echo 1 ;;\n'
                    'esac\n')
    shim.chmod(0o755)
    return sandbox


def test_interface_status_reports_each_interface(raspi):
    _, answer = call(raspi, 'interface', 'status')
    assert answer['result'] == {'spi': {'available': True, 'enabled': True},
                                'i2c': {'available': True, 'enabled': False},
                                'serial': {'available': True, 'enabled': False}}


def test_interface_enable_runs_the_raspi_config_commands(raspi):
    _, answer = call(raspi, 'interface', 'enable', 'serial')
    assert answer['result']['reboot_required'] is True
    log = calls(raspi)
    assert 'raspi-config nonint do_serial_cons 1' in log
    assert 'raspi-config nonint do_serial_hw 0' in log


def test_interface_enable_rejects_unknown_names(raspi):
    result, answer = call(raspi, 'interface', 'enable', 'spi; id')
    assert result.returncode == 2 and 'error' in answer
    assert not any('do_' in line for line in calls(raspi))


def test_interface_without_raspi_config_is_reported_unavailable(sandbox):
    _, answer = call(sandbox, 'interface', 'status', PHONIEBOX_RASPI_CONFIG='/nonexistent/raspi-config')
    assert answer['result']['spi'] == {'available': False, 'enabled': False}


def test_sudoers_allows_exactly_the_interface_actions():
    text = SUDOERS.read_text()
    for action in ('interface status', 'interface enable spi',
                   'interface enable i2c', 'interface enable serial'):
        assert f'/usr/lib/phoniebox/apply-settings {action}' in text
