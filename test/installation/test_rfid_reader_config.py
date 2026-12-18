import importlib.util
from pathlib import Path

from ruamel.yaml import YAML


ROOT = Path(__file__).parents[2]
READER_CONFIG_PATH = (
    ROOT
    / "src"
    / "jukebox"
    / "components"
    / "rfid"
    / "configure"
    / "reader_config.py"
)
spec = importlib.util.spec_from_file_location("reader_config", READER_CONFIG_PATH)
reader_config = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader_config)


def test_adding_readers_preserves_existing_entries_and_backs_up(tmp_path):
    settings_path = tmp_path / "settings" / "rfid.yaml"
    settings_path.parent.mkdir()
    original = (
        "rfid:\n"
        "  readers:\n"
        "    read_00:\n"
        "      module: generic_usb\n"
        "custom: preserved\n"
    )
    settings_path.write_text(original)

    added = reader_config.append_reader_config(
        settings_path,
        {
            "rfid": {
                "readers": {
                    "read_00": {"module": "pn532_i2c_py532"},
                    "read_01": {"module": "rc522_spi"},
                }
            }
        },
        tmp_path / "backups",
    )

    yaml = YAML()
    with settings_path.open(encoding="utf-8") as settings_file:
        settings = yaml.load(settings_file)
    assert added == 2
    assert list(settings["rfid"]["readers"]) == ["read_00", "read_01", "read_02"]
    assert settings["rfid"]["readers"]["read_00"]["module"] == "generic_usb"
    assert settings["custom"] == "preserved"
    backups = list((tmp_path / "backups").iterdir())
    assert len(backups) == 1
    assert (backups[0] / "rfid.yaml").read_text() == original


def test_adding_no_reader_does_not_change_existing_config(tmp_path):
    settings_path = tmp_path / "rfid.yaml"
    original = "rfid:\n  readers: {}\n"
    settings_path.write_text(original)

    added = reader_config.append_reader_config(
        settings_path, {"rfid": {"readers": {}}}, tmp_path / "backups"
    )

    assert added == 0
    assert settings_path.read_text() == original
    assert not (tmp_path / "backups").exists()
