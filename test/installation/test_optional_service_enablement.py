import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
HELPERS = ROOT / 'installation' / 'includes' / '02_helpers.sh'
OPTIMIZE_BOOT = ROOT / 'installation' / 'routines' / 'optimize_boot_time.sh'


def test_missing_optional_service_is_skipped_during_disable():
    harness = r'''
source "$1"

log() { printf '%s\n' "$*" >> "$CALLS"; }
exit_on_error() { printf '%s\n' "$*" >&2; exit 42; }
systemctl() {
    if [[ "$1" == 'show' ]]; then
        printf 'not-found\n'
        return 0
    fi
    printf 'unexpected systemctl call: %s\n' "$*" >&2
    return 1
}
sudo() {
    printf 'unexpected sudo call: %s\n' "$*" >&2
    return 1
}

_optimize_disable_optional_service raspi-config.service
'''
    result = subprocess.run(
        [
            'bash',
            '-c',
            harness,
            'test-missing-optional-service-disable',
            str(OPTIMIZE_BOOT),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_missing_optional_service_passes_enablement_check():
    harness = r'''
source "$1"
log() { printf '%s\n' "$*"; }
exit_on_error() { printf '%s\n' "$*" >&2; exit 42; }
systemctl() {
    [[ "$1" == 'show' && "$2" == '--property=LoadState' && "$3" == '--value' ]] \
        || return 1
    printf 'not-found\n'
}

verify_optional_service_enablement raspi-config.service disabled
'''
    result = subprocess.run(
        ['bash', '-c', harness, 'test-missing-optional-service-check', str(HELPERS)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert 'not installed' in result.stdout


def test_optional_service_query_errors_fail_explicitly():
    harness = r'''
source "$1"
log() { :; }
exit_on_error() { printf '%s\n' "$*" >&2; exit 42; }
systemctl() { return 1; }

verify_optional_service_enablement raspi-config.service disabled
'''
    result = subprocess.run(
        ['bash', '-c', harness, 'test-optional-service-query-error', str(HELPERS)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 42
    assert 'could not check whether service raspi-config.service is installed' in (
        result.stderr
    )
