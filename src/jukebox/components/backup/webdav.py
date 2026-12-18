# RPi-Jukebox-RFID Version 3
# Copyright (c) See file LICENSE in project root folder
"""Minimal WebDAV client (Nextcloud, OpenCloud, ownCloud, ...) based on `requests`"""
import posixpath
import urllib.parse
import xml.etree.ElementTree as ET
from typing import List, NamedTuple, Optional

import requests

TIMEOUT = 20
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
DAV = '{DAV:}'


class WebDavError(Exception):
    pass


def describe(error: Exception, host: str) -> str:
    """Short, readable reason for a failed request (instead of urllib3's long repr)"""
    text = str(error)
    if isinstance(error, requests.exceptions.SSLError):
        if 'CERTIFICATE_VERIFY_FAILED' in text or 'self-signed' in text or 'self signed' in text:
            return (f"The certificate of {host} is not trusted. "
                    "Use a valid certificate, or accept self-signed certificates.")
        return f"Secure connection to {host} failed"
    if isinstance(error, requests.exceptions.Timeout):
        return f"{host} did not answer in time"
    if isinstance(error, requests.exceptions.ConnectionError):
        lowered = text.lower()
        if any(m in lowered for m in ('name or service not known', 'nameresolutionerror',
                                       'temporary failure in name resolution', 'getaddrinfo')):
            return f"Cannot find {host}: the name could not be resolved. Check the address and the DNS/network settings."
        if 'refused' in lowered:
            return f"{host} refused the connection. Check the address and port."
        if 'no route to host' in lowered or 'network is unreachable' in lowered:
            return f"{host} is not reachable from this device (no route). Check the network."
        return f"Cannot connect to {host}"
    return f"Request to {host} failed"


HTTP_HINTS = {
    404: "Not found. Check the WebDAV URL.",
    405: "The server does not allow this here. Check that the URL is a WebDAV address.",
    409: "A parent folder is missing on the server.",
    413: "The server rejected the file as too large.",
    423: "The file is locked on the server.",
    429: "The server is busy. Try again later.",
    500: "The server reported an internal error.",
    502: "The server is not reachable behind its proxy (bad gateway).",
    503: "The server is temporarily unavailable.",
    507: "The server has no storage space left.",
}


def http_error(action: str, status: int) -> WebDavError:
    hint = HTTP_HINTS.get(status)
    return WebDavError(f"{action} (HTTP {status}). {hint}" if hint else f"{action} (HTTP {status})")


class RemoteFile(NamedTuple):
    name: str
    size: int
    modified: str


class WebDavClient:
    def __init__(self, url: str, username: str, password: str, directory: str = '', verify_tls: bool = True):
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            raise WebDavError("URL must start with http:// or https://")
        self._base = url.strip().rstrip('/')
        self._host = parsed.hostname or parsed.netloc
        self._dir = [p for p in directory.strip().split('/') if p and p not in ('.', '..')]
        self._session = requests.Session()
        self._session.auth = (username, password)
        self._session.verify = verify_tls

    def _url(self, *parts: str) -> str:
        segments = self._dir + [p for p in parts if p]
        return '/'.join([self._base] + [urllib.parse.quote(s) for s in segments])

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        try:
            response = self._session.request(method, url, timeout=TIMEOUT, allow_redirects=False, **kwargs)
        except requests.exceptions.RequestException as e:
            raise WebDavError(describe(e, self._host)) from e
        if response.status_code in (301, 302, 307, 308):
            raise WebDavError("The server redirects. Use the final WebDAV URL (check http vs https and a trailing path).")
        if response.status_code == 401:
            raise WebDavError("Login failed (HTTP 401). Check username and password; "
                              "use an app password if the server requires one.")
        if response.status_code == 403:
            raise WebDavError("Access denied (HTTP 403). The account may not be allowed to write to this folder.")
        return response

    def ensure_directory(self) -> None:
        """Create the target directory (and parents) if necessary"""
        for i in range(1, len(self._dir) + 1):
            url = '/'.join([self._base] + [urllib.parse.quote(s) for s in self._dir[:i]])
            response = self._request('MKCOL', url)
            # 405: already exists (some servers answer 301/409 for existing, handled by PROPFIND check below)
            if response.status_code not in (201, 405):
                if response.status_code == 409:
                    raise http_error("Cannot create the folder", 409)
                raise http_error("Cannot create the folder", response.status_code)

    def check(self) -> None:
        """Verify credentials and URL, and that the directory exists or can be created"""
        response = self._request('PROPFIND', self._url(), headers={'Depth': '0'})
        if response.status_code == 404:
            self.ensure_directory()
            return
        if response.status_code != 207:
            raise http_error("Unexpected answer from the server", response.status_code)

    def upload(self, name: str, data: bytes) -> None:
        self.ensure_directory()
        response = self._request('PUT', self._url(name), data=data)
        if response.status_code not in (200, 201, 204):
            raise http_error("Upload failed", response.status_code)

    def download(self, name: str) -> bytes:
        response = self._request('GET', self._url(name), stream=True)
        if response.status_code != 200:
            raise http_error("Download failed", response.status_code)
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_DOWNLOAD_BYTES:
                raise WebDavError("Backup file is unexpectedly large")
        return bytes(data)

    def delete(self, name: str) -> None:
        response = self._request('DELETE', self._url(name))
        if response.status_code not in (200, 204, 404):
            raise http_error("Delete failed", response.status_code)

    def list(self, prefix: str = '', suffix: str = '') -> List[RemoteFile]:
        response = self._request('PROPFIND', self._url(), headers={'Depth': '1'})
        if response.status_code == 404:
            return []
        if response.status_code != 207:
            raise http_error("Listing the backups failed", response.status_code)
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError as e:
            raise WebDavError("Server sent an unreadable listing") from e
        files = []
        for item in root.iter(f'{DAV}response'):
            href = item.findtext(f'{DAV}href') or ''
            name = posixpath.basename(urllib.parse.unquote(urllib.parse.urlsplit(href).path).rstrip('/'))
            if not name or not name.startswith(prefix) or not name.endswith(suffix):
                continue
            prop = item.find(f'{DAV}propstat/{DAV}prop')
            if prop is None or prop.find(f'{DAV}resourcetype/{DAV}collection') is not None:
                continue
            size = prop.findtext(f'{DAV}getcontentlength')
            files.append(RemoteFile(name, int(size) if size and size.isdigit() else 0,
                                    prop.findtext(f'{DAV}getlastmodified') or ''))
        # Names embed a UTC timestamp, so sorting by name is chronological
        return sorted(files, key=lambda f: f.name, reverse=True)


def open_client(settings: dict, password: Optional[str]) -> WebDavClient:
    return WebDavClient(settings['url'], settings['username'], password or '',
                        settings.get('directory', ''), settings.get('verify_tls', True))
