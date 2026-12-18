import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
WEBAPP_SETUP = ROOT / 'installation' / 'routines' / 'setup_jukebox_webapp.sh'


def _configure_listener(config, ipv6_disable_file):
    harness = r'''
source "$2"
WEBAPP_NGINX_SITE_DEFAULT_CONF="$1"
exit_on_error() { printf '%s\n' "$*" >&2; exit 42; }
log() { :; }
sudo() { "$@"; }
_jukebox_webapp_disable_ipv6_listener_if_unavailable \
    "${WEBAPP_NGINX_SITE_DEFAULT_CONF}" "$3"
'''
    return subprocess.run(
        [
            'bash',
            '-c',
            harness,
            'test-nginx-ipv6-listener',
            str(config),
            str(WEBAPP_SETUP),
            str(ipv6_disable_file),
        ],
        check=False,
        capture_output=True,
        text=True,
    )


def test_removes_ipv6_listener_when_ipv6_is_unavailable(tmp_path):
    config = tmp_path / 'default'
    config.write_text(
        'listen 80 default_server;\n'
        'listen [::]:80 default_server;\n',
    )
    ipv6_disable_file = tmp_path / 'disable_ipv6'
    ipv6_disable_file.write_text('1\n')

    result = _configure_listener(config, ipv6_disable_file)

    assert result.returncode == 0, result.stderr
    assert config.read_text() == 'listen 80 default_server;\n'


def test_keeps_ipv6_listener_when_ipv6_is_enabled(tmp_path):
    config = tmp_path / 'default'
    original_config = (
        'listen 80 default_server;\n'
        'listen [::]:80 default_server;\n'
    )
    config.write_text(original_config)
    ipv6_disable_file = tmp_path / 'disable_ipv6'
    ipv6_disable_file.write_text('0\n')

    result = _configure_listener(config, ipv6_disable_file)

    assert result.returncode == 0, result.stderr
    assert config.read_text() == original_config


def test_removes_ipv6_listener_when_kernel_ipv6_setting_is_absent(tmp_path):
    config = tmp_path / 'default'
    config.write_text('listen [::]:80 default_server;\n')
    ipv6_disable_file = tmp_path / 'missing-disable_ipv6'

    result = _configure_listener(config, ipv6_disable_file)

    assert result.returncode == 0, result.stderr
    assert config.read_text() == ''
