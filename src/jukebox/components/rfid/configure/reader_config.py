from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import tempfile

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap


def _write_atomically(yaml, data, config_file: Path) -> None:
    mode = config_file.stat().st_mode & 0o777 if config_file.exists() else 0o644
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=config_file.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            yaml.dump(data, temporary_file)
        os.chmod(temporary_path, mode)
        os.replace(temporary_path, config_file)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _append_readers(readers: dict, new_readers: dict) -> None:
    next_reader_number = 0
    for reader in new_readers.values():
        while f"read_{next_reader_number:02d}" in readers:
            next_reader_number += 1
        readers[f"read_{next_reader_number:02d}"] = reader
        next_reader_number += 1


def append_reader_config(config_file: Path, additions: dict, backup_root: Path) -> int:
    config_file = Path(config_file)
    backup_root = Path(backup_root)
    config_file.parent.mkdir(parents=True, exist_ok=True)

    yaml = YAML()
    yaml.preserve_quotes = True
    if config_file.exists():
        with config_file.open(encoding="utf-8") as settings_file:
            existing = yaml.load(settings_file)
    else:
        existing = CommentedMap()
    if existing is None:
        existing = CommentedMap()
    if not isinstance(existing, dict):
        raise ValueError(f"RFID settings must be a YAML mapping: {config_file}")

    new_rfid = additions.get("rfid")
    if not isinstance(new_rfid, dict):
        return 0
    new_readers = new_rfid.get("readers")
    if not isinstance(new_readers, dict):
        raise ValueError("New RFID settings must contain a readers mapping.")
    if not new_readers:
        return 0

    rfid_settings = existing.setdefault("rfid", CommentedMap())
    if not isinstance(rfid_settings, dict):
        raise ValueError(f"RFID settings must be a mapping: {config_file}")
    readers = rfid_settings.setdefault("readers", CommentedMap())
    if not isinstance(readers, dict):
        raise ValueError(f"RFID readers must be a mapping: {config_file}")

    _append_readers(readers, new_readers)

    backup_dir = None
    if config_file.exists():
        backup_dir = backup_root / datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%S.%fZ"
        )
        backup_dir.mkdir(parents=True, exist_ok=False)
        shutil.copy2(config_file, backup_dir / config_file.name)

    _write_atomically(yaml, existing, config_file)

    if backup_dir is not None:
        print(f"Previous RFID settings backed up to {backup_dir}")
    return len(new_readers)
