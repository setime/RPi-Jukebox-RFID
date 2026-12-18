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
            'PHONIEBOX_SMB_GLOBAL_CONF': str(tmp_path / 'phoniebox-global.conf'),
            'PHONIEBOX_SMB_USERMAP': str(tmp_path / 'phoniebox.usermap'),
            'PHONIEBOX_SMB_CREDENTIALS': str(tmp_path / 'phoniebox.credentials'),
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


def test_samba_custom_username_is_mapped_and_status_reports_login(sandbox):
    result, _ = call(sandbox, 'samba', 'enable', stdin='long-enough-1\nmusic\n')
    assert result.returncode == 0, result.stdout
    assert (sandbox['tmp'] / 'phoniebox.usermap').read_text() == f'{sandbox["user"]} = music\n'
    smb = (sandbox['tmp'] / 'smb.conf').read_text()
    assert smb.splitlines()[0] == '[global]'
    assert smb.splitlines()[1] == f'include = {sandbox["tmp"] / "phoniebox-global.conf"}'
    assert f'smbpasswd -s -a {sandbox["user"]} <<long-enough-1|long-enough-1|>>' in calls(sandbox)
    _, answer = call(sandbox, 'samba', 'status')
    assert answer['result']['username'] == 'music'
    assert answer['result']['password'] == 'long-enough-1'


def test_samba_default_username_needs_no_mapping(sandbox):
    call(sandbox, 'samba', 'enable', stdin='long-enough-1\n')
    assert (sandbox['tmp'] / 'phoniebox.usermap').read_text() == ''
    _, answer = call(sandbox, 'samba', 'status')
    assert answer['result']['username'] == sandbox['user']


@pytest.mark.parametrize('name', ['bad name', '-x', 'a' * 33, 'x=y', 'a\tb'])
def test_samba_enable_rejects_bad_usernames(sandbox, name):
    result, answer = call(sandbox, 'samba', 'enable', stdin=f'long-enough-1\n{name}\n')
    assert result.returncode == 2
    assert 'User name' in answer['error']


def test_samba_enable_is_idempotent_and_keeps_other_config(sandbox):
    for _ in range(2):
        result, _ = call(sandbox, 'samba', 'enable', stdin='long-enough-1\n')
        assert result.returncode == 0
    smb = (sandbox['tmp'] / 'smb.conf').read_text()
    assert smb.count('include =') == 2  # global map + share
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


@pytest.fixture
def hotspot(sandbox):
    """A fake NetworkManager: nmcli shim that logs calls, a profile directory and dnsmasq"""
    nm_dir = sandbox['tmp'] / 'nm'
    nm_dir.mkdir()
    nmcli = sandbox['tmp'] / 'bin' / 'nmcli'
    nmcli.write_text('#!/bin/sh\n'
                     'echo "nmcli $*" >> "$SHIM_LOG"\n'
                     'case "$*" in\n'
                     '  "-t -f DEVICE,TYPE device") printf "lo:loopback\\nwlan0:wifi\\n" ;;\n'
                     '  "-t -f NAME connection show --active") printf "%s\\n" "$SHIM_ACTIVE" ;;\n'
                     '  "-t -f SSID device wifi list ifname wlan0 --rescan yes") printf "%s" "$SHIM_WIFI_LIST" ;;\n'
                     'esac\n')
    nmcli.chmod(0o755)
    dnsmasq = sandbox['tmp'] / 'dnsmasq'
    dnsmasq.write_text('')
    sandbox['env'].update({
        'PHONIEBOX_NM_DIR': str(nm_dir),
        'PHONIEBOX_NMCLI': str(nmcli),
        'PHONIEBOX_DNSMASQ': str(dnsmasq),
        'PHONIEBOX_SYSTEMD_DIR': str(sandbox['tmp'] / 'systemd'),
        'PHONIEBOX_IW': str(sandbox['tmp'] / 'bin' / 'iw'),
        'SHIM_ACTIVE': 'preconfigured',
        'SHIM_STATIONS': '0',
        'SHIM_WIFI_LIST': '',
    })
    (sandbox['tmp'] / 'systemd').mkdir()
    iw = sandbox['tmp'] / 'bin' / 'iw'
    iw.write_text('#!/bin/sh\n'
                  'echo "iw $*" >> "$SHIM_LOG"\n'
                  'i=0\n'
                  'while [ "$i" -lt "$SHIM_STATIONS" ]; do\n'
                  '  echo "Station aa:bb:cc:dd:ee:0$i (on wlan0)"; i=$((i+1))\n'
                  'done\n')
    iw.chmod(0o755)
    sandbox['profile'] = nm_dir / 'phoniebox-hotspot.nmconnection'
    return sandbox


def test_hotspot_status_before_setup(hotspot):
    result, answer = call(hotspot, 'hotspot', 'status')

    assert result.returncode == 0, result.stdout
    assert answer['result'] == {'available': True, 'configured': False, 'enabled': False,
                                'active': False, 'ssid': '', 'ip': '10.42.0.1'}


def test_hotspot_is_unavailable_without_dnsmasq(hotspot):
    result, answer = call(hotspot, 'hotspot', 'status',
                          PHONIEBOX_DNSMASQ=str(hotspot['tmp'] / 'missing'))

    assert answer['result']['available'] is False
    result, answer = call(hotspot, 'hotspot', 'enable', stdin='Box\nlongenough1\n',
                          PHONIEBOX_DNSMASQ=str(hotspot['tmp'] / 'missing'))
    assert result.returncode == 2
    assert 'NetworkManager and dnsmasq' in answer['error']
    assert not hotspot['profile'].exists()


def test_hotspot_enable_writes_a_private_fallback_profile(hotspot):
    result, answer = call(hotspot, 'hotspot', 'enable', stdin='My Box\nsecret-pass1\n')

    assert result.returncode == 0, result.stdout
    profile = hotspot['profile']
    assert stat.S_IMODE(profile.stat().st_mode) == 0o600
    text = profile.read_text()
    for line in ('id=phoniebox-hotspot', 'type=wifi', 'interface-name=wlan0', 'autoconnect=true',
                 'autoconnect-priority=-100', 'mode=ap', 'ssid=My Box', 'key-mgmt=wpa-psk',
                 'psk=secret-pass1', 'address1=10.42.0.1/24', 'method=shared'):
        assert line in text.splitlines()
    assert answer['result'] == {'available': True, 'configured': True, 'enabled': True,
                                'active': False, 'ssid': 'My Box', 'ip': '10.42.0.1'}
    # The password only travels through stdin and the private file, never argv or the answer.
    assert 'secret-pass1' not in result.stdout
    assert not any('secret-pass1' in line.split('<<')[0] for line in calls(hotspot))
    assert 'nmcli connection reload' in calls(hotspot)
    # Enabling must not switch the current connection.
    assert not any(' connection up' in line for line in calls(hotspot))


def test_hotspot_reenable_keeps_the_profile_identity(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    first = next(line for line in hotspot['profile'].read_text().splitlines() if line.startswith('uuid='))

    call(hotspot, 'hotspot', 'enable', stdin='Other\nsecret-pass2\n')

    text = hotspot['profile'].read_text()
    assert first in text.splitlines()
    assert 'ssid=Other' in text and 'psk=secret-pass2' in text


def test_hotspot_disable_keeps_the_settings_but_stops_autoconnect(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')

    result, answer = call(hotspot, 'hotspot', 'disable', SHIM_ACTIVE='phoniebox-hotspot')

    assert result.returncode == 0, result.stdout
    text = hotspot['profile'].read_text()
    assert 'autoconnect=false' in text.splitlines()
    assert 'ssid=Box' in text.splitlines()
    assert 'nmcli connection down phoniebox-hotspot' in calls(hotspot)
    assert answer['result']['enabled'] is False
    assert answer['result']['configured'] is True
    assert answer['result']['ssid'] == 'Box'


def test_hotspot_status_reports_an_active_hotspot(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')

    _, answer = call(hotspot, 'hotspot', 'status', SHIM_ACTIVE='phoniebox-hotspot')

    assert answer['result']['active'] is True


def test_hotspot_disable_without_a_profile_does_nothing(hotspot):
    result, answer = call(hotspot, 'hotspot', 'disable')

    assert result.returncode == 0
    assert answer['result']['configured'] is False
    assert not hotspot['profile'].exists()


@pytest.mark.parametrize('stdin', [
    '\nlongenough1\n',                    # empty name
    ('x' * 33) + '\nlongenough1\n',       # name too long
    ('ä' * 17) + '\nlongenough1\n',       # more than 32 bytes in UTF-8
    ' Box\nlongenough1\n',                # leading space
    'Box\nshort\n',                       # password too short
    'Box\n' + 'p' * 64 + '\n',            # password too long
    'Box\npässword123\n',                 # not ASCII
    'Box\n\n',                            # empty password
    'Box\n',                              # password missing
])
def test_hotspot_enable_rejects_invalid_input(hotspot, stdin):
    result, answer = call(hotspot, 'hotspot', 'enable', stdin=stdin)

    assert result.returncode == 2
    assert 'error' in answer
    assert not hotspot['profile'].exists()
    assert not any(' connection reload' in line for line in calls(hotspot))


def test_hotspot_enable_escapes_backslashes_in_the_keyfile(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='a\\b\nsecret\\pass1\n')

    text = hotspot['profile'].read_text().splitlines()
    assert 'ssid=a\\\\b' in text
    assert 'psk=secret\\\\pass1' in text
    _, answer = call(hotspot, 'hotspot', 'status')
    assert answer['result']['ssid'] == 'a\\b'


def test_hotspot_unknown_actions_are_rejected(hotspot):
    for args in (['hotspot'], ['hotspot', 'start'], ['hotspot', 'status', 'x'],
                 ['hotspot', 'enable', 'x']):
        result, answer = call(hotspot, *args)
        assert result.returncode == 2
        assert answer == {'error': 'Unknown action.'}


def test_sudoers_allows_exactly_the_hotspot_actions():
    text = SUDOERS.read_text()
    for action in ('hotspot status', 'hotspot enable', 'hotspot disable'):
        assert f'/usr/lib/phoniebox/apply-settings {action}' in text


WIFI_SCAN = ('Home:80:WPA2\\n\\nHome:60:WPA2\\nCafe\\:Free:45:\\n'
             'Office:70:WPA2 802.1X\\n:10:WPA2\\n')


@pytest.fixture
def wifi(hotspot):
    nmcli = hotspot['tmp'] / 'bin' / 'nmcli'
    nmcli.write_text('#!/bin/sh\n'
                     'echo "nmcli $*" >> "$SHIM_LOG"\n'
                     'case "$*" in\n'
                     '  "-t -f DEVICE,TYPE device") printf "lo:loopback\\nwlan0:wifi\\n" ;;\n'
                     '  "-t -f NAME connection show --active") printf "%s\\n" "$SHIM_ACTIVE" ;;\n'
                     '  "-t -f SSID,SIGNAL,SECURITY device wifi list --rescan auto")'
                     ' printf "$SHIM_SCAN" ;;\n'
                     'esac\n')
    hotspot['env']['SHIM_SCAN'] = WIFI_SCAN
    hotspot['env']['SHIM_ACTIVE'] = 'Home'
    return hotspot


def wifi_files(sandbox):
    return sorted((sandbox['tmp'] / 'nm').glob('phoniebox-wifi-*.nmconnection'))


def test_wifi_add_writes_a_private_profile_and_never_leaks_the_password(wifi):
    result, answer = call(wifi, 'wifi', 'add', stdin='Home\nsecret-pass1\n0\n')

    assert result.returncode == 0, result.stdout
    (profile,) = wifi_files(wifi)
    assert stat.S_IMODE(profile.stat().st_mode) == 0o600
    lines = profile.read_text().splitlines()
    for line in ('id=Home', 'type=wifi', 'mode=infrastructure', 'key-mgmt=wpa-psk',
                 'psk=secret-pass1', 'ssid=72;111;109;101;', 'autoconnect=true'):
        assert line in lines
    assert 'hidden=true' not in lines
    (entry,) = answer['result']
    assert entry['ssid'] == 'Home' and entry['secured'] and entry['active']
    assert 'secret-pass1' not in result.stdout
    assert not any('secret-pass1' in line.split('<<')[0] for line in calls(wifi))
    assert 'nmcli connection reload' in calls(wifi)
    assert not any(' connection up' in line for line in calls(wifi))


def test_wifi_open_and_hidden_networks(wifi):
    _, answer = call(wifi, 'wifi', 'add', stdin='Cafe;Free\n\n1\n')

    (profile,) = wifi_files(wifi)
    text = profile.read_text()
    assert 'wifi-security' not in text and 'hidden=true' in text.splitlines()
    (entry,) = answer['result']
    assert entry['ssid'] == 'Cafe;Free'
    assert entry['secured'] is False and entry['hidden'] is True


def test_wifi_add_with_known_name_updates_the_profile(wifi):
    call(wifi, 'wifi', 'add', stdin='Home\nsecret-pass1\n0\n')
    first = wifi_files(wifi)[0]
    _, answer = call(wifi, 'wifi', 'add', stdin='Home\nanother-pass2\n0\n')

    assert wifi_files(wifi) == [first]
    assert 'psk=another-pass2' in first.read_text().splitlines()
    assert len(answer['result']) == 1


def test_wifi_list_ignores_the_hotspot_and_other_connection_types(wifi):
    call(wifi, 'hotspot', 'enable', stdin='Box\nlongenough1\n')
    (wifi['tmp'] / 'nm' / 'wired.nmconnection').write_text(
        '[connection]\nid=wired\nuuid=33333333-3333-3333-3333-333333333333\ntype=ethernet\n')
    (wifi['tmp'] / 'nm' / 'preconfigured.nmconnection').write_text(
        '[connection]\nid=preconfigured\nuuid=44444444-4444-4444-4444-444444444444\n'
        'type=wifi\nautoconnect-priority=5\n[wifi]\nssid=Imager Net\n'
        '[wifi-security]\nkey-mgmt=wpa-psk\npsk=hidden-secret\n')

    _, answer = call(wifi, 'wifi', 'list')

    assert answer['result'] == [{'uuid': '44444444-4444-4444-4444-444444444444',
                                 'ssid': 'Imager Net', 'secured': True, 'hidden': False,
                                 'priority': 5, 'active': False}]


def test_wifi_remove_deletes_only_the_matching_wifi_profile(wifi):
    _, added = call(wifi, 'wifi', 'add', stdin='Home\nsecret-pass1\n0\n')
    call(wifi, 'hotspot', 'enable', stdin='Box\nlongenough1\n')
    uuid_ = added['result'][0]['uuid']

    result, answer = call(wifi, 'wifi', 'remove', stdin=f'{uuid_}\n')

    assert result.returncode == 0 and answer['result'] == []
    assert wifi_files(wifi) == []
    assert wifi['profile'].exists()


@pytest.mark.parametrize('action', ['remove', 'connect'])
@pytest.mark.parametrize('identifier', ['../etc/passwd', '', 'not-a-uuid',
                                        '55555555-5555-5555-5555-555555555555'])
def test_wifi_remove_and_connect_reject_unknown_networks(wifi, action, identifier):
    result, answer = call(wifi, 'wifi', action, stdin=f'{identifier}\n')

    assert result.returncode == 2 and 'error' in answer
    assert not any(' connection up' in line for line in calls(wifi))


def test_wifi_connect_brings_the_stored_profile_up(wifi):
    _, added = call(wifi, 'wifi', 'add', stdin='Home\nsecret-pass1\n0\n')
    uuid_ = added['result'][0]['uuid']

    result, answer = call(wifi, 'wifi', 'connect', stdin=f'{uuid_}\n')

    assert result.returncode == 0 and answer['result'] == {'connecting': 'Home'}
    import time
    for _ in range(50):
        if f'nmcli connection up uuid {uuid_}' in calls(wifi):
            break
        time.sleep(0.1)
    assert f'nmcli connection up uuid {uuid_}' in calls(wifi)


def test_wifi_scan_merges_duplicates_and_sorts_by_signal(wifi):
    result, answer = call(wifi, 'wifi', 'scan')

    assert result.returncode == 0, result.stdout
    assert answer['result'] == [
        {'ssid': 'Home', 'signal': 80, 'secured': True},
        {'ssid': 'Office', 'signal': 70, 'secured': True},
        {'ssid': 'Cafe:Free', 'signal': 45, 'secured': False},
    ]


@pytest.mark.parametrize('stdin', [
    '\npass-word-1\n0\n',           # empty name
    'x' * 33 + '\n\n0\n',           # name too long
    'bad\tname\n\n0\n',             # control character
    'Home\nshort\n0\n',             # password too short
    'Home\n' + 'p' * 64 + '\n0\n',  # password too long
    'Home\npässword-1\n0\n',        # non-ASCII password
])
def test_wifi_add_rejects_invalid_input(wifi, stdin):
    result, answer = call(wifi, 'wifi', 'add', stdin=stdin)

    assert result.returncode == 2 and 'error' in answer
    assert wifi_files(wifi) == []


def test_wifi_unknown_actions_are_rejected(wifi):
    for args in (['wifi'], ['wifi', 'bogus'], ['wifi', 'list', 'x'], ['wifi', 'add', 'x']):
        result, answer = call(wifi, *args)
        assert result.returncode == 2 and answer == {'error': 'Unknown action.'}


def test_sudoers_allows_exactly_the_wifi_actions():
    text = SUDOERS.read_text()
    for action in ('list', 'scan', 'add', 'remove', 'connect'):
        assert f'/usr/lib/phoniebox/apply-settings wifi {action}' in text


def test_hostname_set_does_not_rewrite_an_up_to_date_hosts_file(sandbox):
    hosts = sandbox['tmp'] / 'hosts'
    hosts.write_text('127.0.0.1\tlocalhost\n127.0.1.1\tnewname\n')
    before = hosts.stat().st_mtime_ns

    result, _ = call(sandbox, 'hostname', 'set', stdin='newname\n')

    assert result.returncode == 0
    assert hosts.stat().st_mtime_ns == before


def known_network(hotspot, name='Home', ssid='HomeNet', **extra):
    lines = ['[connection]', f'id={name}', 'type=wifi', *[f'{k}={v}' for k, v in extra.items()],
             '', '[wifi]', 'mode=infrastructure', f'ssid={ssid}']
    (Path(hotspot['env']['PHONIEBOX_NM_DIR']) / f'{name}.nmconnection').write_text('\n'.join(lines) + '\n')


def watch(hotspot, **env):
    result, answer = call(hotspot, 'hotspot', 'watch', **env)
    assert result.returncode == 0, result.stdout
    return answer['result']


def test_enabling_installs_and_starts_the_watch_timer(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')

    systemd = hotspot['tmp'] / 'systemd'
    service = (systemd / 'phoniebox-hotspot-watch.service').read_text()
    timer = (systemd / 'phoniebox-hotspot-watch.timer').read_text()
    assert 'ExecStart=/usr/lib/phoniebox/apply-settings hotspot watch' in service
    assert 'Type=oneshot' in service
    assert 'OnUnitActiveSec=2min' in timer and 'WantedBy=timers.target' in timer
    assert any(line.startswith('systemctl enable --now phoniebox-hotspot-watch.timer')
               for line in calls(hotspot))


def test_disabling_stops_the_watch_timer(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')

    call(hotspot, 'hotspot', 'disable')

    assert any(line.startswith('systemctl disable --now phoniebox-hotspot-watch.timer')
               for line in calls(hotspot))


def test_watch_does_nothing_without_a_hotspot_profile(hotspot):
    assert watch(hotspot) == {'action': 'none', 'reason': 'not-configured'}


def test_watch_does_nothing_while_the_hotspot_is_not_running(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot)

    assert watch(hotspot, SHIM_WIFI_LIST='HomeNet\n') == {'action': 'none', 'reason': 'inactive'}
    assert not any(' connection down' in line or ' connection up' in line for line in calls(hotspot))


def test_watch_returns_to_a_known_network_that_is_back_in_range(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot, name='Home', ssid='HomeNet')

    answer = watch(hotspot, SHIM_ACTIVE='phoniebox-hotspot', SHIM_WIFI_LIST='Neighbour\nHomeNet\n')

    assert answer == {'action': 'left-hotspot', 'network': 'HomeNet', 'connected': True}
    log = calls(hotspot)
    assert log.index('nmcli connection down phoniebox-hotspot') < log.index('nmcli connection up Home')


def test_watch_never_cuts_off_a_connected_device(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot)

    answer = watch(hotspot, SHIM_ACTIVE='phoniebox-hotspot', SHIM_STATIONS='1', SHIM_WIFI_LIST='HomeNet\n')

    assert answer == {'action': 'none', 'reason': 'clients'}
    assert not any(' connection down' in line for line in calls(hotspot))


def test_watch_stays_when_the_known_network_is_not_in_range(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot)

    answer = watch(hotspot, SHIM_ACTIVE='phoniebox-hotspot', SHIM_WIFI_LIST='Neighbour\n')

    assert answer == {'action': 'none', 'reason': 'not-in-range'}
    assert not any(' connection down' in line for line in calls(hotspot))


def test_watch_ignores_the_hotspot_itself_and_disabled_or_access_point_profiles(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot, name='Off', ssid='OffNet', autoconnect='false')
    nm = Path(hotspot['env']['PHONIEBOX_NM_DIR'])
    (nm / 'Other-AP.nmconnection').write_text(
        '[connection]\nid=Other-AP\ntype=wifi\n\n[wifi]\nmode=ap\nssid=ApNet\n')

    answer = watch(hotspot, SHIM_ACTIVE='phoniebox-hotspot', SHIM_WIFI_LIST='OffNet\nApNet\nBox\n')

    assert answer == {'action': 'none', 'reason': 'no-known-networks'}


def test_watch_stays_when_the_clients_cannot_be_counted(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    known_network(hotspot)

    answer = watch(hotspot, SHIM_ACTIVE='phoniebox-hotspot', SHIM_WIFI_LIST='HomeNet\n',
                   PHONIEBOX_IW=str(hotspot['tmp'] / 'missing-iw'))

    assert answer == {'action': 'none', 'reason': 'clients-unknown'}


def test_status_installs_the_watch_timer_for_a_hotspot_enabled_before_it_existed(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    for unit in (hotspot['tmp'] / 'systemd').iterdir():
        unit.unlink()
    log_before = len(calls(hotspot))

    call(hotspot, 'hotspot', 'status')

    assert (hotspot['tmp'] / 'systemd' / 'phoniebox-hotspot-watch.timer').exists()
    assert any(line.startswith('systemctl enable --now phoniebox-hotspot-watch.timer')
               for line in calls(hotspot)[log_before:])


def test_status_does_not_install_a_timer_for_a_disabled_hotspot(hotspot):
    call(hotspot, 'hotspot', 'enable', stdin='Box\nsecret-pass1\n')
    call(hotspot, 'hotspot', 'disable')
    for unit in (hotspot['tmp'] / 'systemd').iterdir():
        unit.unlink()

    call(hotspot, 'hotspot', 'status')

    assert not (hotspot['tmp'] / 'systemd' / 'phoniebox-hotspot-watch.timer').exists()
