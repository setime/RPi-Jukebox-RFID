from pathlib import Path

from ruamel.yaml import YAML

from installation.migrate_settings import migrate_settings, restore_settings


def test_migration_preserves_user_values_and_backs_up_changes(tmp_path):
    settings_dir = tmp_path / "settings"
    defaults_dir = tmp_path / "defaults"
    backup_root = tmp_path / "backups"
    settings_dir.mkdir()
    defaults_dir.mkdir()
    settings_path = settings_dir / "jukebox.yaml"
    settings_path.write_text("system:\n  box_name: My Box\ncustom: true\n")
    (settings_dir / "logger.yaml").write_text("version: 1\n")
    (defaults_dir / "jukebox.default.yaml").write_text(
        "system:\n  box_name: Jukebox\n  new_option: true\nnew_section:\n  enabled: false\n"
    )
    (defaults_dir / "logger.default.yaml").write_text(
        "version: 1\nhandlers:\n  console: {}\n"
    )

    migrate_settings(settings_dir, defaults_dir, backup_root)

    yaml = YAML()
    with settings_path.open() as settings_file:
        settings = yaml.load(settings_file)
    assert settings["system"]["box_name"] == "My Box"
    assert settings["system"]["new_option"] is True
    assert settings["new_section"]["enabled"] is False
    backups = list(backup_root.iterdir())
    assert len(backups) == 1
    assert (backups[0] / "jukebox.yaml").read_text().startswith("system:")


def test_migration_is_idempotent_and_initializes_missing_files(tmp_path):
    settings_dir = tmp_path / "settings"
    defaults_dir = tmp_path / "defaults"
    backup_root = tmp_path / "backups"
    defaults_dir.mkdir()
    (defaults_dir / "jukebox.default.yaml").write_text("system:\n  box_name: Jukebox\n")
    (defaults_dir / "logger.default.yaml").write_text("version: 1\n")

    migrate_settings(settings_dir, defaults_dir, backup_root)
    migrate_settings(settings_dir, defaults_dir, backup_root)

    assert (settings_dir / "jukebox.yaml").is_file()
    assert (settings_dir / "logger.yaml").is_file()
    assert not backup_root.exists()


def test_restore_replaces_settings_from_backup(tmp_path):
    settings_dir = tmp_path / "settings"
    backup_dir = tmp_path / "backup"
    settings_dir.mkdir()
    backup_dir.mkdir()
    (settings_dir / "jukebox.yaml").write_text("system: changed\n")
    (backup_dir / "jukebox.yaml").write_text("system: original\n")

    restore_settings(settings_dir, backup_dir)

    assert (settings_dir / "jukebox.yaml").read_text() == "system: original\n"
