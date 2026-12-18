# RPi-Jukebox-RFID Version 3
# Copyright (c) See file LICENSE in project root folder
"""Create and read settings snapshots (tar.gz with a manifest).

Only an explicit allow-list of files is ever packed or restored. Secrets such as
the WebDAV credentials and the Spotify tokens live in other files and are
therefore never part of a snapshot.
"""
import hashlib
import io
import json
import os
import tarfile
import time
from typing import Dict

from ruamel.yaml import YAML

FORMAT_VERSION = 1
MANIFEST_NAME = 'manifest.json'
# Settings that make up a user's configuration. Order is irrelevant.
SETTINGS_FILES = (
    'cards.yaml',
    'jukebox.yaml',
    'rfid.yaml',
    'gpio.yaml',
    'evdev.yaml',
    'sync_rfidcards.yaml',
)
MAX_FILE_BYTES = 5 * 1024 * 1024


class SnapshotError(Exception):
    pass


def collect(settings_dir: str) -> Dict[str, bytes]:
    """Read the allow-listed files that exist in `settings_dir`"""
    files = {}
    for name in SETTINGS_FILES:
        path = os.path.join(settings_dir, name)
        if os.path.isfile(path):
            with open(path, 'rb') as stream:
                files[name] = stream.read()
    if not files:
        raise SnapshotError(f"No settings files found in {settings_dir}")
    return files


def content_hash(files: Dict[str, bytes]) -> str:
    """Hash over file names and contents; independent of timestamps"""
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + b'\0' + hashlib.sha256(files[name]).digest())
    return digest.hexdigest()


def build(files: Dict[str, bytes], box_name: str = '', app_version: str = '') -> bytes:
    """Return the tar.gz bytes for `files`"""
    manifest = {
        'format': FORMAT_VERSION,
        'created': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'box_name': box_name,
        'app_version': app_version,
        'content_hash': content_hash(files),
        'files': {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
        for name, data in [(MANIFEST_NAME, json.dumps(manifest, indent=2).encode())] + sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = int(time.time())
            info.mode = 0o600
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def parse(archive: bytes) -> tuple:
    """Validate an archive and return (manifest, files). Raises SnapshotError."""
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:gz') as tar:
            members = {m.name: m for m in tar.getmembers()}
            if MANIFEST_NAME not in members:
                raise SnapshotError("Not a Phoniebox backup: manifest is missing")
            manifest = json.loads(_read_member(tar, members[MANIFEST_NAME]))
            if manifest.get('format') != FORMAT_VERSION:
                raise SnapshotError(f"Unsupported backup format {manifest.get('format')!r}")
            files = {}
            for name, member in members.items():
                if name == MANIFEST_NAME:
                    continue
                # Anything outside the allow-list (also paths, links, ...) is ignored
                if name not in SETTINGS_FILES or not member.isfile():
                    continue
                files[name] = _read_member(tar, member)
    except (tarfile.TarError, EOFError, OSError, ValueError) as e:
        raise SnapshotError(f"Backup archive is unreadable: {e}") from e
    if not files:
        raise SnapshotError("Backup does not contain any settings files")
    for name, data in files.items():
        expected = manifest.get('files', {}).get(name)
        if expected != hashlib.sha256(data).hexdigest():
            raise SnapshotError(f"Checksum mismatch for {name}")
        _validate_yaml(name, data)
    return manifest, files


def _read_member(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    if member.size > MAX_FILE_BYTES:
        raise SnapshotError(f"{member.name} is too large")
    stream = tar.extractfile(member)
    if stream is None:
        raise SnapshotError(f"{member.name} is not a regular file")
    return stream.read()


def _validate_yaml(name: str, data: bytes) -> None:
    try:
        YAML(typ='safe').load(data)
    except Exception as e:
        raise SnapshotError(f"{name} is not valid YAML: {e}") from e


def write_files(settings_dir: str, files: Dict[str, bytes]) -> None:
    """Replace the settings files atomically, keeping the previous ones as *.before-restore"""
    for name, data in files.items():
        if name not in SETTINGS_FILES:
            raise SnapshotError(f"Refusing to write {name}")
        path = os.path.join(settings_dir, name)
        tmp = f"{path}.restore-tmp"
        with open(tmp, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if os.path.exists(path):
            os.replace(path, f"{path}.before-restore")
        os.replace(tmp, path)
