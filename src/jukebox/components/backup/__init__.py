# RPi-Jukebox-RFID Version 3
# Copyright (c) See file LICENSE in project root folder
"""
Back up the user settings to a WebDAV server (Nextcloud, OpenCloud, ...) and restore them.

Connection settings (including the password) are kept in `backup_webdav.json` next to the
other settings, readable by the service user only. That file is never part of a backup and
the password is never sent to the Web App.
"""
import json
import logging
import os
import re
import threading
import time
from typing import Optional

import jukebox.cfghandler
import jukebox.plugs as plugin

from . import snapshot
from .webdav import WebDavError, open_client

logger = logging.getLogger('jb.backup')
cfg = jukebox.cfghandler.get_handler('jukebox')

SETTINGS_FILE_NAME = 'backup_webdav.json'
FILE_PREFIX = 'phoniebox-'
FILE_SUFFIX = '.tar.gz'
CHECK_INTERVAL_SEC = 15 * 60
FIRST_CHECK_DELAY_SEC = 120
INTERVAL_CHOICES_HOURS = (6, 12, 24, 24 * 7)

DEFAULTS = {
    'url': '',
    'username': '',
    'password': '',
    'directory': 'Phoniebox',
    'verify_tls': True,
    'enabled': False,
    'interval_hours': 24,
    'keep': 10,
    # State
    'last_success': 0,
    'last_hash': '',
    'last_error': '',
}
NAME_RE = re.compile(r'^phoniebox-[A-Za-z0-9._-]+\.tar\.gz$')

_lock = threading.RLock()
_stop = threading.Event()
_thread: Optional[threading.Thread] = None


class BackupError(Exception):
    pass


# ---------------------------------------------------------------------------
# Storage of connection settings
# ---------------------------------------------------------------------------
def _settings_dir() -> str:
    loaded_from = cfg.loaded_from
    if not loaded_from:
        raise BackupError("Settings directory is unknown")
    return os.path.dirname(os.path.abspath(loaded_from))


def _load() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(os.path.join(_settings_dir(), SETTINGS_FILE_NAME)) as stream:
            data.update(json.load(stream))
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        logger.error(f"Cannot read {SETTINGS_FILE_NAME}: {e}")
    return data


def _save(data: dict) -> None:
    path = os.path.join(_settings_dir(), SETTINGS_FILE_NAME)
    tmp = f"{path}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(data, stream, indent=2)
    os.replace(tmp, path)


def _public(data: dict) -> dict:
    next_due = 0
    if data['enabled']:
        next_due = int(data['last_success'] + data['interval_hours'] * 3600)
    return {
        'url': data['url'],
        'username': data['username'],
        'password_set': bool(data['password']),
        'directory': data['directory'],
        'verify_tls': data['verify_tls'],
        'enabled': data['enabled'],
        'interval_hours': data['interval_hours'],
        'interval_choices': list(INTERVAL_CHOICES_HOURS),
        'keep': data['keep'],
        'last_success': data['last_success'],
        'last_error': data['last_error'],
        'next_due': next_due,
    }


def _client(data: dict):
    if not data['url'] or not data['username']:
        raise BackupError("WebDAV is not configured")
    return open_client(data, data['password'])


def _box_slug() -> str:
    name = cfg.getn('system', 'box_name', default='Jukebox') or 'Jukebox'
    return re.sub(r'[^A-Za-z0-9._-]+', '_', str(name)).strip('._-')[:40] or 'Jukebox'


# ---------------------------------------------------------------------------
# RPC API
# ---------------------------------------------------------------------------
@plugin.register
def get_status() -> dict:
    """Connection settings (without password) and the state of the last backup"""
    with _lock:
        return _public(_load())


@plugin.register
def set_settings(url: str, username: str, password: Optional[str] = None, directory: str = 'Phoniebox',
                 verify_tls: bool = True, enabled: bool = False, interval_hours: int = 24, keep: int = 10) -> dict:
    """Store the WebDAV settings. `password=None` keeps the stored password."""
    if interval_hours not in INTERVAL_CHOICES_HOURS:
        raise BackupError(f"interval_hours must be one of {INTERVAL_CHOICES_HOURS}")
    if not 1 <= int(keep) <= 100:
        raise BackupError("keep must be between 1 and 100")
    with _lock:
        data = _load()
        if password is not None:
            data['password'] = password
        data.update(url=url.strip(), username=username.strip(), directory=directory.strip().strip('/'),
                    verify_tls=bool(verify_tls), enabled=bool(enabled), interval_hours=int(interval_hours),
                    keep=int(keep))
        if data['enabled']:
            _client(data)  # validates URL and that credentials are present
        _save(data)
        return _public(data)


@plugin.register
def test_connection() -> str:
    """Check URL, credentials and the target directory"""
    with _lock:
        data = _load()
    try:
        _client(data).check()
    except (WebDavError, BackupError) as e:
        raise BackupError(str(e)) from e
    return 'ok'


@plugin.register
def backup_now(force: bool = True) -> dict:
    """Upload a snapshot of the settings now. Without `force`, unchanged settings are skipped."""
    with _lock:
        data = _load()
        try:
            client = _client(data)
            files = snapshot.collect(_settings_dir())
            digest = snapshot.content_hash(files)
            if not force and digest == data['last_hash']:
                data['last_success'] = int(time.time())
                _save(data)
                return {'uploaded': False, 'name': None}
            name = f"{FILE_PREFIX}{_box_slug()}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}{FILE_SUFFIX}"
            client.upload(name, snapshot.build(files, box_name=_box_slug()))
            data.update(last_success=int(time.time()), last_hash=digest, last_error='')
            _save(data)
            _prune(client, data['keep'])
            logger.info(f"Settings backup uploaded as {name}")
            return {'uploaded': True, 'name': name}
        except (WebDavError, snapshot.SnapshotError, BackupError, OSError) as e:
            data['last_error'] = str(e)
            try:
                _save(data)
            except OSError:
                pass
            logger.error(f"Settings backup failed: {e}")
            raise BackupError(str(e)) from e


def _prune(client, keep: int) -> None:
    """Remove the oldest backups of this box beyond `keep`; other boxes' files stay untouched"""
    own = f"{FILE_PREFIX}{_box_slug()}-"
    try:
        for old in client.list(own, FILE_SUFFIX)[keep:]:
            client.delete(old.name)
    except WebDavError as e:
        logger.warning(f"Cleaning up old backups failed: {e}")


@plugin.register
def list_backups() -> list:
    """Backups available on the server, newest first"""
    with _lock:
        data = _load()
    try:
        remote = _client(data).list(FILE_PREFIX, FILE_SUFFIX)
    except (WebDavError, BackupError) as e:
        raise BackupError(str(e)) from e
    return [{'name': f.name, 'size': f.size, 'modified': f.modified} for f in remote if NAME_RE.match(f.name)]


@plugin.register
def restore(name: str, restart: bool = True) -> dict:
    """Download backup `name`, validate it and replace the settings files.

    The previous files are kept next to the new ones as `*.before-restore`.
    Connection settings are not touched. The service restarts afterwards so that the
    restored settings take effect (and are not overwritten from memory).
    """
    if not NAME_RE.match(name):
        raise BackupError("Invalid backup name")
    with _lock:
        data = _load()
        try:
            archive = _client(data).download(name)
            manifest, files = snapshot.parse(archive)
            snapshot.write_files(_settings_dir(), files)
        except (WebDavError, snapshot.SnapshotError, BackupError, OSError) as e:
            logger.error(f"Restore of {name} failed: {e}")
            raise BackupError(str(e)) from e
        # The restored settings equal that backup, so do not upload it again right away
        data.update(last_hash=manifest.get('content_hash', ''), last_error='')
        _save(data)
    logger.info(f"Restored settings from {name}: {', '.join(sorted(files))}")
    if restart:
        plugin.call_ignore_errors('host', 'restart_service')
    return {'restored': sorted(files), 'created': manifest.get('created'), 'restarting': bool(restart)}


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------
def _scheduler() -> None:
    # Check regularly instead of sleeping for the whole interval: the Jukebox is often powered off,
    # so "due" is judged from the time of the last successful backup, not from the start-up time.
    if _stop.wait(FIRST_CHECK_DELAY_SEC):
        return
    while True:
        try:
            with _lock:
                data = _load()
            due = data['enabled'] and time.time() - data['last_success'] >= data['interval_hours'] * 3600
            if due:
                backup_now(force=False)
        except Exception as e:  # keep the scheduler alive whatever happens
            logger.error(f"Scheduled backup failed: {e}")
        if _stop.wait(CHECK_INTERVAL_SEC):
            return


@plugin.finalize
def finalize():
    global _thread
    _stop.clear()
    _thread = threading.Thread(target=_scheduler, name='backup.scheduler', daemon=True)
    _thread.start()


@plugin.atexit
def atexit(**ignored_kwargs):
    _stop.set()
    return _thread
