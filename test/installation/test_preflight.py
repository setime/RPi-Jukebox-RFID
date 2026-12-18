import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
PREFLIGHT = ROOT / "installation" / "preflight.sh"


def run_preflight(os_id, codename, architecture, model, is_raspberry_pi_os="false"):
    harness = (
        'source "$1"; preflight_validate_target "$2" "$3" "$4" "$5" "$6"'
    )
    return subprocess.run(
        [
            "bash",
            "-c",
            harness,
            "test-preflight",
            str(PREFLIGHT),
            os_id,
            codename,
            architecture,
            model,
            is_raspberry_pi_os,
        ],
        check=False,
        capture_output=True,
        text=True,
    )


def test_accepts_bookworm_zero_2_w_on_arm64():
    result = run_preflight(
        "raspbian", "bookworm", "arm64", "Raspberry Pi Zero 2 W Rev 1.0"
    )
    assert result.returncode == 0, result.stderr


def test_accepts_debian_identity_only_with_raspberry_pi_os_marker():
    result = run_preflight(
        "debian", "bookworm", "arm64", "Raspberry Pi Zero 2 W", "true"
    )
    assert result.returncode == 0, result.stderr


def test_rejects_debian_identity_without_raspberry_pi_os_marker():
    result = run_preflight(
        "debian", "bookworm", "arm64", "Raspberry Pi Zero 2 W", "false"
    )
    assert result.returncode != 0
    assert "Raspberry Pi OS Bookworm" in result.stderr


def test_rejects_non_bookworm_os():
    result = run_preflight(
        "raspbian", "trixie", "arm64", "Raspberry Pi Zero 2 W"
    )
    assert result.returncode != 0
    assert "Bookworm" in result.stderr


def test_rejects_other_boards_and_architectures():
    wrong_board = run_preflight("raspbian", "bookworm", "arm64", "Raspberry Pi 4")
    wrong_arch = run_preflight(
        "raspbian", "bookworm", "armhf", "Raspberry Pi Zero 2 W"
    )
    assert wrong_board.returncode != 0
    assert "Zero 2 W" in wrong_board.stderr
    assert wrong_arch.returncode != 0
    assert "arm64" in wrong_arch.stderr
