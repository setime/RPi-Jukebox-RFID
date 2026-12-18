#!/usr/bin/env python3
"""Merge newly shipped defaults into Phoniebox settings without replacing user values."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import tempfile

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap


SETTING_FILES = ("jukebox.yaml", "logger.yaml")


def merge_defaults(settings, defaults):
    """Add missing default keys recursively, preserving existing values."""
    changed = False
    for key, default_value in defaults.items():
        if key not in settings:
            settings[key] = default_value
            changed = True
        elif isinstance(settings[key], dict) and isinstance(default_value, dict):
            changed = merge_defaults(settings[key], default_value) or changed
    return changed


def write_atomically(path, yaml, data, mode):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            yaml.dump(data, temporary_file)
        os.chmod(temporary_path, mode)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def restore_settings(settings_dir, backup_dir):
    settings_dir.mkdir(parents=True, exist_ok=True)
    restored = 0
    for filename in SETTING_FILES:
        source = backup_dir / filename
        if not source.is_file():
            continue
        destination = settings_dir / filename
        mode = source.stat().st_mode & 0o777
        with source.open("rb") as backup_file:
            data = backup_file.read()
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=settings_dir, delete=False
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(data)
            os.chmod(temporary_path, mode)
            os.replace(temporary_path, destination)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
        restored += 1
    if restored == 0:
        raise FileNotFoundError(f"No supported settings backups found in {backup_dir}")
    print(f"Restored {restored} settings file(s) from {backup_dir}")


def migrate_settings(settings_dir, defaults_dir, backup_root):
    settings_dir.mkdir(parents=True, exist_ok=True)
    yaml = YAML()
    yaml.preserve_quotes = True
    backup_dir = backup_root / datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S.%fZ"
    )
    backed_up = False

    for filename in SETTING_FILES:
        settings_path = settings_dir / filename
        defaults_path = defaults_dir / filename.replace(".yaml", ".default.yaml")
        if not defaults_path.is_file():
            raise FileNotFoundError(f"Missing settings defaults: {defaults_path}")
        with defaults_path.open(encoding="utf-8") as defaults_file:
            defaults = yaml.load(defaults_file)
        if not isinstance(defaults, dict):
            raise ValueError(f"Settings defaults must be a YAML mapping: {defaults_path}")

        if not settings_path.exists():
            shutil.copy2(defaults_path, settings_path)
            print(f"Created {settings_path} from defaults")
            continue

        with settings_path.open(encoding="utf-8") as settings_file:
            settings = yaml.load(settings_file)
        if settings is None:
            settings = CommentedMap()
        if not isinstance(settings, dict):
            raise ValueError(f"Settings must be a YAML mapping: {settings_path}")

        if not merge_defaults(settings, defaults):
            continue

        if not backed_up:
            backup_dir.mkdir(parents=True, exist_ok=False)
            backed_up = True
        shutil.copy2(settings_path, backup_dir / filename)
        mode = settings_path.stat().st_mode & 0o777
        write_atomically(settings_path, yaml, settings, mode)
        print(f"Merged defaults into {settings_path}")

    if backed_up:
        print(f"Settings backup: {backup_dir}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings-dir", type=Path, required=True)
    parser.add_argument("--defaults-dir", type=Path)
    parser.add_argument("--backup-root", type=Path)
    parser.add_argument("--restore-backup", type=Path)
    args = parser.parse_args()

    if args.restore_backup:
        restore_settings(args.settings_dir, args.restore_backup)
        return
    if args.defaults_dir is None or args.backup_root is None:
        parser.error("--defaults-dir and --backup-root are required for migration")
    migrate_settings(args.settings_dir, args.defaults_dir, args.backup_root)


if __name__ == "__main__":
    main()
