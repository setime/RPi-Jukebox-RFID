import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


@pytest.fixture
def project(tmp_path):
    shutil.copy(ROOT / 'run_jukebox.sh', tmp_path / 'run_jukebox.sh')
    (tmp_path / '.venv' / 'bin').mkdir(parents=True)
    jukebox = tmp_path / 'src' / 'jukebox'
    jukebox.mkdir(parents=True)
    (jukebox / 'run_jukebox.py').write_text(
        'import os, sys\nprint("VENV=" + os.environ.get("VIRTUAL_ENV", ""))\n'
        'print("ARGS=" + ",".join(sys.argv[1:]))\n')
    return tmp_path


def run(project, *args):
    return subprocess.run(['bash', str(project / 'run_jukebox.sh'), *args],
                          capture_output=True, text=True, check=False)


def link_python(project):
    (project / '.venv' / 'bin' / 'python').symlink_to(sys.executable)


def test_runs_without_an_activate_script(project):
    link_python(project)

    result = run(project, '--flag')

    assert result.returncode == 0, result.stderr
    assert f'VENV={project}/.venv' in result.stdout
    assert 'ARGS=--flag' in result.stdout


def test_uses_activate_when_present(project):
    link_python(project)
    (project / '.venv' / 'bin' / 'activate').write_text(
        'export VIRTUAL_ENV="activated"\nexport PATH="$PWD/.venv/bin:$PATH"\n')

    result = run(project)

    assert result.returncode == 0, result.stderr
    assert 'VENV=activated' in result.stdout


def test_fails_clearly_without_a_virtual_environment(project):
    result = run(project)

    assert result.returncode == 1
    assert 'No virtual environment found' in result.stdout
