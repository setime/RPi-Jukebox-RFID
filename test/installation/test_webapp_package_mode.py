import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]
WEBAPP_ROUTINE = ROOT / "installation" / "routines" / "setup_jukebox_webapp.sh"


def test_package_mode_uses_bundled_webapp_without_git_or_download(tmp_path):
    build_dir = tmp_path / "src" / "webapp" / "build"
    build_dir.mkdir(parents=True)
    harness = r'''
source "$1"
INSTALLATION_PATH="$2"
ENABLE_WEBAPP_PROD_DOWNLOAD=package
ENABLE_WEBAPP=true
print_lc() { printf '%s\n' "$*"; }
verify_dirs_exists() { [[ -d "$1" ]]; }
exit_on_error() { printf '%s\n' "$*" >&2; exit 42; }
_jukebox_webapp_register_as_system_service_with_nginx() { echo configured; }
_jukebox_webapp_check() { echo checked; }
_run_setup_jukebox_webapp
'''
    result = subprocess.run(
        [
            "bash",
            "-c",
            harness,
            "test-webapp-package-mode",
            str(WEBAPP_ROUTINE),
            str(tmp_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "Using the Web App bundle included in the Debian package" in result.stdout
    assert "configured" in result.stdout
    assert "checked" in result.stdout
