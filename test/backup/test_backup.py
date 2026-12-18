import http.server
import importlib
import io
import json
import os
import sys
import tarfile
import threading
import urllib.parse

import pytest

import jukebox.plugs as plugin


def _passthrough(obj=None, **ignored):
    return (lambda f: f) if obj is None else obj


class FakeDav(http.server.BaseHTTPRequestHandler):
    store = {}   # path -> bytes
    dirs = set()
    require = ('user', 'secret')

    def log_message(self, *args):
        pass

    def _auth(self):
        import base64
        expected = base64.b64encode(b'%s:%s' % tuple(x.encode() for x in self.require)).decode()
        if self.headers.get('Authorization') != f'Basic {expected}':
            self.send_response(401)
            self.end_headers()
            return False
        return True

    def _path(self):
        return urllib.parse.unquote(self.path).rstrip('/')

    def do_MKCOL(self):
        if not self._auth():
            return
        p = self._path()
        code = 405 if p in self.dirs else 201
        self.dirs.add(p)
        self.send_response(code)
        self.end_headers()

    def do_PUT(self):
        if not self._auth():
            return
        self.store[self._path()] = self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(201)
        self.end_headers()

    def do_GET(self):
        if not self._auth():
            return
        data = self.store.get(self._path())
        self.send_response(200 if data is not None else 404)
        self.send_header('Content-Length', str(len(data or b'')))
        self.end_headers()
        self.wfile.write(data or b'')

    def do_DELETE(self):
        if not self._auth():
            return
        self.store.pop(self._path(), None)
        self.send_response(204)
        self.end_headers()

    def do_PROPFIND(self):
        if not self._auth():
            return
        p = self._path()
        if p not in self.dirs:
            self.send_response(404)
            self.end_headers()
            return
        items = [f'<d:response><d:href>{p}/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/>'
                 '</d:resourcetype></d:prop></d:propstat></d:response>']
        if self.headers.get('Depth') == '1':
            for k, v in self.store.items():
                if k.startswith(p + '/'):
                    items.append(f'<d:response><d:href>{urllib.parse.quote(k)}</d:href><d:propstat><d:prop>'
                                 f'<d:getcontentlength>{len(v)}</d:getcontentlength>'
                                 '<d:getlastmodified>Fri, 18 Dec 2026 10:00:00 GMT</d:getlastmodified>'
                                 '<d:resourcetype/></d:prop></d:propstat></d:response>')
        body = ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + ''.join(items) + '</d:multistatus>').encode()
        self.send_response(207)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def dav():
    FakeDav.store, FakeDav.dirs = {}, {'/dav'}
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakeDav)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_address[1]}/dav'
    server.shutdown()


@pytest.fixture
def backup(tmp_path, monkeypatch):
    for name in ('register', 'initialize', 'finalize', 'atexit'):
        monkeypatch.setattr(plugin, name, _passthrough)
    calls = []
    monkeypatch.setattr(plugin, 'call_ignore_errors', lambda *a, **k: calls.append(a))
    sys.modules.pop('components.backup', None)
    module = importlib.import_module('components.backup')
    (tmp_path / 'jukebox.yaml').write_text('system:\n  box_name: Test Box\n')
    (tmp_path / 'cards.yaml').write_text('1234:\n  action: x\n')
    (tmp_path / 'spotify_tokens.json').write_text('{"secret": 1}')
    monkeypatch.setattr(module.cfg, '_loaded_from', str(tmp_path / 'jukebox.yaml'), raising=False)
    module.cfg.loaded_from = str(tmp_path / 'jukebox.yaml')
    module.calls = calls
    module.snapshot = importlib.import_module("components.backup.snapshot")
    yield module
    sys.modules.pop('components.backup', None)


def configure(backup, url, **kw):
    return backup.set_settings(url=url, username='user', password='secret', directory='Phoniebox', **kw)


def test_snapshot_roundtrip_and_allow_list(backup, tmp_path):
    snapshot = backup.snapshot
    (tmp_path / 'cards.yaml').write_text('a: 1\n')
    (tmp_path / 'spotify_tokens.json').write_text('{}')
    files = snapshot.collect(str(tmp_path))
    assert set(files) == {'cards.yaml'} | ({'jukebox.yaml'} if 'jukebox.yaml' in files else set())
    assert 'spotify_tokens.json' not in files
    manifest, parsed = snapshot.parse(snapshot.build(files))
    assert parsed == files and manifest['content_hash'] == snapshot.content_hash(files)


def test_parse_rejects_hostile_archives(backup):
    snapshot = backup.snapshot
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
        data = b'x'
        for name in ('manifest.json', '../evil.yaml'):
            info = tarfile.TarInfo(name)
            info.size = 1
            tar.addfile(info, io.BytesIO(data))
    with pytest.raises(snapshot.SnapshotError):
        snapshot.parse(buffer.getvalue())
    with pytest.raises(snapshot.SnapshotError):
        snapshot.parse(b'not a tarball')


def test_parse_rejects_corrupt_checksum_and_bad_yaml(backup):
    snapshot = backup.snapshot
    good = snapshot.build({'cards.yaml': b'a: 1\n'})
    manifest, _ = snapshot.parse(good)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as tar:
        for name, data in (('manifest.json', json.dumps(manifest).encode()), ('cards.yaml', b'a: [1\n')):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    with pytest.raises(snapshot.SnapshotError, match='Checksum'):
        snapshot.parse(buffer.getvalue())


def test_status_never_exposes_password(backup, dav):
    status = configure(backup, dav)
    assert status['password_set'] is True and 'password' not in status
    mode = os.stat(os.path.join(backup._settings_dir(), backup.SETTINGS_FILE_NAME)).st_mode & 0o777
    assert mode == 0o600


def test_backup_list_restore_cycle(backup, dav, tmp_path):
    snapshot = backup.snapshot
    configure(backup, dav)
    assert backup.test_connection() == 'ok'
    result = backup.backup_now()
    assert result['uploaded'] and result['name'].startswith('phoniebox-Jukebox-')
    # Secrets file is not part of the upload
    uploaded = next(iter(FakeDav.store.values()))
    assert b'secret' not in uploaded and 'spotify_tokens.json' not in snapshot.parse(uploaded)[1]
    assert [b['name'] for b in backup.list_backups()] == [result['name']]

    (tmp_path / 'cards.yaml').write_text('broken: true\n')
    outcome = backup.restore(result['name'])
    assert (tmp_path / 'cards.yaml').read_text() == '1234:\n  action: x\n'
    assert (tmp_path / 'cards.yaml.before-restore').read_text() == 'broken: true\n'
    assert outcome['restarting'] and backup.calls == [('host', 'restart_service')]
    # WebDAV connection settings survive a restore
    assert backup.get_status()['password_set'] is True


def test_unchanged_settings_are_not_uploaded_by_schedule(backup, dav):
    configure(backup, dav)
    assert backup.backup_now(force=False)['uploaded'] is True
    assert backup.backup_now(force=False)['uploaded'] is False
    assert len(FakeDav.store) == 1


def test_retention_keeps_newest(backup, dav, monkeypatch):
    configure(backup, dav, keep=2)
    stamps = iter(['20260101T000000Z', '20260102T000000Z', '20260103T000000Z'])
    import time as real_time
    fake = type("T", (), {"strftime": staticmethod(lambda fmt, t=None: next(stamps)),
                          "gmtime": staticmethod(real_time.gmtime), "time": staticmethod(real_time.time)})
    monkeypatch.setattr(backup, "time", fake)
    for _ in range(3):
        backup.backup_now()
    names = sorted(os.path.basename(k) for k in FakeDav.store)
    assert [n.split('-')[-1] for n in names] == ['20260102T000000Z.tar.gz', '20260103T000000Z.tar.gz']


def test_wrong_password_reports_error_and_stores_it(backup, dav):
    backup.set_settings(url=dav, username='user', password='nope')
    with pytest.raises(backup.BackupError, match='Login failed'):
        backup.backup_now()
    assert 'Login failed' in backup.get_status()['last_error']


def test_restore_rejects_path_names(backup, dav):
    configure(backup, dav)
    with pytest.raises(backup.BackupError):
        backup.restore('../../etc/passwd')


def test_unresolvable_host_gives_a_readable_message(backup):
    backup.set_settings(url='https://no-such-host.invalid/dav/', username='u', password='p')
    with pytest.raises(backup.BackupError) as error:
        backup.test_connection()
    message = str(error.value)
    assert 'no-such-host.invalid' in message and 'could not be resolved' in message
    assert 'HTTPSConnectionPool' not in message


def test_refused_connection_gives_a_readable_message(backup):
    backup.set_settings(url='http://127.0.0.1:9/dav/', username='u', password='p')
    with pytest.raises(backup.BackupError, match='refused the connection'):
        backup.test_connection()


def test_http_status_hints(backup):
    webdav = importlib.import_module('components.backup.webdav')
    assert 'storage space' in str(webdav.http_error('Upload failed', 507))
    assert str(webdav.http_error('Upload failed', 418)) == 'Upload failed (HTTP 418)'
