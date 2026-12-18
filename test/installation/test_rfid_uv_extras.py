import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import Mock


ROOT = Path(__file__).parents[2]
CONFIGURE_PATH = ROOT / "src/jukebox/components/rfid/configure/__init__.py"


def _load_configure_module(monkeypatch):
    jukebox = types.ModuleType("jukebox")
    jukebox.__path__ = []
    misc = types.ModuleType("misc")
    misc.__path__ = []
    simplecolors = types.ModuleType("misc.simplecolors")
    simplecolors.Colors = types.SimpleNamespace(lightgreen=None)
    inputminus = types.ModuleType("misc.inputminus")
    inputminus.input_yesno = Mock(return_value=True)

    for name, module in {
        "jukebox": jukebox,
        "jukebox.cfghandler": types.ModuleType("jukebox.cfghandler"),
        "misc": misc,
        "misc.simplecolors": simplecolors,
        "misc.inputminus": inputminus,
    }.items():
        monkeypatch.setitem(sys.modules, name, module)

    spec = importlib.util.spec_from_file_location("rfid_configure", CONFIGURE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reader_dependency_install_syncs_matching_uv_extra(tmp_path, monkeypatch):
    configure = _load_configure_module(monkeypatch)
    reader_path = (
        tmp_path
        / "src/jukebox/components/rfid/hardware/pn532_i2c_py532"
    )
    reader_path.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        '[project.optional-dependencies]\n'
        '"reader-pn532-i2c-py532" = ["py532lib"]\n',
        encoding="utf-8",
    )
    run = Mock()
    monkeypatch.setattr(configure.subprocess, "run", run)

    configure.reader_install_dependencies(str(reader_path), "auto")

    command = run.call_args.args[0]
    assert command[1:6] == ["sync", "--locked", "--extra", "reader-pn532-i2c-py532", "--inexact"]
    assert command[-2:] == ["--python", sys.executable]
    assert run.call_args.kwargs["cwd"] == tmp_path
    assert run.call_args.kwargs["check"] is True
