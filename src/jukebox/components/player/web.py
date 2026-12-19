"""Web source: podcasts and live streams that can be browsed, searched, played and saved offline.

Subscriptions are kept in a small JSON file. Podcast feeds are read on demand (and cached, so
browsing and playing already downloaded episodes still works without internet).
Episodes can be saved into the music library as ``Podcasts/<show>/<date> - <title>.<ext>``.
"""

import errno
import hashlib
import json
import logging
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import deque
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests


logger = logging.getLogger('jb.player.web')

PROVIDER = 'web'
KIND_PODCAST = 'podcast'
KIND_STREAM = 'stream'
URI_PREFIX = 'web:'

FEED_TIMEOUT = 15
FEED_MAX_BYTES = 20 * 1024 * 1024
CACHE_TTL = 300
MAX_EPISODES = 1000
MAX_PLAYLIST = 200
MIN_FREE_BYTES = 300 * 1024 * 1024
DOWNLOAD_FOLDER = 'Podcasts'
AUDIO_EXTENSIONS = ('.mp3', '.m4a', '.aac', '.ogg', '.oga', '.opus', '.flac', '.wav')

#: Public feeds of German children's programmes
SUGGESTIONS = [
    {
        'kind': KIND_PODCAST,
        'name': 'Ohrenbär',
        'url': 'https://www.ohrenbaer.de/podcast/podcast.xml/feed=podcast.xml',
    },
    {
        'kind': KIND_PODCAST,
        'name': 'Kakadu',
        'url': 'https://www.kakadu.de/kakadu-104.xml',
    },
]


class WebError(RuntimeError):
    """An expected problem with a web source (unreachable, not a feed, ...)"""

    def __init__(self, message, code='web_error'):
        super().__init__(message)
        self.code = code


def source_id(url):
    return hashlib.sha1(url.strip().encode('utf-8')).hexdigest()[:10]


def content_uri(kind, sid):
    return f'{URI_PREFIX}{kind}:{sid}'


def parse_content_uri(uri):
    """Return (kind, id) for ``web:<kind>:<id>``"""
    parts = (uri or '').split(':')
    if len(parts) != 3 or parts[0] != 'web' or parts[1] not in (KIND_PODCAST, KIND_STREAM):
        raise WebError(f"Unsupported web library URI '{uri}'.", 'unsupported_uri')
    return parts[1], parts[2]


def validate_url(url):
    url = (url or '').strip()
    parsed = urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or ' ' in url:
        raise WebError('Please enter a valid http(s) address.', 'invalid_url')
    return url


def safe_name(text, fallback, limit=100):
    """File system friendly version of ``text`` that keeps umlauts and stays readable"""
    cleaned = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', ' ', text or '')
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' .')
    return cleaned[:limit].strip(' .') or fallback


def parse_duration(value):
    if not value:
        return 0
    value = value.strip()
    try:
        if ':' in value:
            seconds = 0
            for part in value.split(':'):
                seconds = seconds * 60 + int(float(part))
            return seconds
        return int(float(value))
    except ValueError:
        return 0


def _local(tag):
    return tag.rsplit('}', 1)[-1]


def _child_text(element, name):
    for child in element:
        if _local(child.tag) == name and child.text and child.text.strip():
            return child.text.strip()
    return ''


def _image(channel):
    for child in channel:
        name = _local(child.tag)
        if name == 'image':
            href = child.get('href')
            if href:
                return href
            url = _child_text(child, 'url')
            if url:
                return url
    return ''


def parse_feed(content):
    """Parse RSS ``content`` (bytes) into ``{title, author, image, episodes}``"""
    if b'<!ENTITY' in content:
        raise WebError('The feed uses XML entities and is rejected for safety.', 'invalid_feed')
    try:
        root = ET.fromstring(content)
    except ET.ParseError as error:
        raise WebError('This address is not a podcast feed (RSS).', 'invalid_feed') from error
    channel = next((child for child in root if _local(child.tag) == 'channel'), None)
    if channel is None:
        raise WebError('This address is not a podcast feed (RSS).', 'invalid_feed')

    episodes = []
    for item in channel:
        if _local(item.tag) != 'item':
            continue
        enclosure = next((child for child in item if _local(child.tag) == 'enclosure'), None)
        url = (enclosure.get('url') or '').strip() if enclosure is not None else ''
        if not url:
            continue
        date = ''
        published = _child_text(item, 'pubDate')
        if published:
            try:
                date = parsedate_to_datetime(published).strftime('%Y-%m-%d')
            except (TypeError, ValueError):
                date = ''
        episodes.append({
            'title': _child_text(item, 'title') or 'Episode',
            'date': date,
            'url': url,
            'duration': parse_duration(_child_text(item, 'duration')),
            'summary': re.sub(r'<[^>]+>', ' ', _child_text(item, 'description'))[:300].strip(),
        })
        if len(episodes) >= MAX_EPISODES:
            break
    return {
        'title': _child_text(channel, 'title'),
        'author': _child_text(channel, 'author'),
        'image': _image(channel),
        'episodes': episodes,
    }


def episode_filename(episode):
    path = unquote(urlparse(episode['url']).path).lower()
    extension = os.path.splitext(path)[1]
    if extension not in AUDIO_EXTENSIONS:
        extension = '.mp3'
    title = safe_name(episode['title'], 'Episode', 110)
    return f"{episode['date']} - {title}{extension}" if episode.get('date') else f'{title}{extension}'


class WebLibraryStore:
    """Subscriptions, downloaded file index and feed cache in one atomically written JSON file"""

    def __init__(self, path):
        self.path = Path(path).expanduser()
        self._lock = threading.RLock()
        self._data = {'sources': [], 'downloads': {}, 'cache': {}}
        self._load()

    def _load(self):
        try:
            loaded = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            for key in self._data:
                if isinstance(loaded.get(key), type(self._data[key])):
                    self._data[key] = loaded[key]

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + '.tmp')
        temporary.write_text(json.dumps(self._data, ensure_ascii=False), encoding='utf-8')
        os.replace(temporary, self.path)

    def sources(self):
        with self._lock:
            return [dict(source) for source in self._data['sources']]

    def get_source(self, sid):
        with self._lock:
            return next((dict(s) for s in self._data['sources'] if s['id'] == sid), None)

    def add_source(self, source):
        with self._lock:
            self._data['sources'].append(source)
            self._save()

    def remove_sources(self, ids):
        with self._lock:
            self._data['sources'] = [s for s in self._data['sources'] if s['id'] not in ids]
            for sid in ids:
                self._data['cache'].pop(sid, None)
            self._save()

    def cache(self, sid):
        with self._lock:
            return self._data['cache'].get(sid)

    def set_cache(self, sid, episodes):
        with self._lock:
            self._data['cache'][sid] = {'fetched': time.time(), 'episodes': episodes}
            self._save()

    def download_path(self, url):
        with self._lock:
            return self._data['downloads'].get(url)

    def set_download(self, url, relative_path):
        with self._lock:
            self._data['downloads'][url] = relative_path
            self._save()

    def forget_download(self, url):
        with self._lock:
            if self._data['downloads'].pop(url, None) is not None:
                self._save()


class WebService:
    """Catalog, search and offline copies of podcasts and streams"""

    def __init__(self, store, music_library_path, update_callback=None, session=None):
        self.store = store
        self._music_library_path = music_library_path
        self._update_callback = update_callback
        self.session = session or requests.Session()
        self._download_lock = threading.RLock()
        self._queue = deque()
        self._worker = None
        self._progress = None
        self._completed = 0
        self._failed = []

    # --- subscriptions -------------------------------------------------------------------------

    def _fetch(self, url):
        try:
            response = self.session.get(
                url, timeout=FEED_TIMEOUT, stream=True,
                headers={'User-Agent': 'Phoniebox', 'Accept': '*/*'},
            )
        except requests.RequestException as error:
            raise WebError(
                f"Could not load '{url}'. Is the Phoniebox connected to the internet?",
                'unreachable',
            ) from error
        try:
            if response.status_code != 200:
                raise WebError(f"'{url}' answered with HTTP status {response.status_code}.", 'bad_status')
            content_type = (response.headers.get('Content-Type') or '').lower()
            if content_type.startswith('audio/') or 'mpegurl' in content_type or 'ogg' in content_type:
                return content_type, b''
            content = b''
            for chunk in response.iter_content(65536):
                content += chunk
                if len(content) > FEED_MAX_BYTES:
                    raise WebError('The feed is too large.', 'invalid_feed')
            return content_type, content
        except requests.RequestException as error:
            raise WebError(f"Could not load '{url}'.", 'unreachable') from error
        finally:
            response.close()

    def add_source(self, url, kind=None, name=None):
        """Add a podcast feed or a stream; the kind is detected when not given"""
        url = validate_url(url)
        sid = source_id(url)
        existing = self.store.get_source(sid)
        if existing:
            return self._item(existing)

        content_type, content = self._fetch(url)
        is_audio = (
            content_type.startswith('audio/') or 'mpegurl' in content_type
            or 'ogg' in content_type or content == b''
        )
        if kind is None:
            kind = KIND_STREAM if is_audio else KIND_PODCAST
        if kind not in (KIND_PODCAST, KIND_STREAM):
            raise WebError(f"Unknown kind '{kind}'.", 'invalid_kind')

        feed = None
        if kind == KIND_PODCAST:
            if is_audio:
                raise WebError('This address is an audio stream, not a podcast feed.', 'invalid_feed')
            feed = parse_feed(content)
            if not feed['episodes']:
                raise WebError('This podcast feed contains no episodes.', 'invalid_feed')

        title = (name or '').strip() or (feed['title'] if feed else '') or urlparse(url).netloc
        source = {
            'id': sid,
            'kind': kind,
            'name': title,
            'url': url,
            'author': feed['author'] if feed else '',
            'image': feed['image'] if feed else '',
        }
        self.store.add_source(source)
        if feed:
            self.store.set_cache(sid, self._cacheable(feed['episodes']))
        return self._item(source)

    def remove_sources(self, content_uris):
        ids = [parse_content_uri(uri)[1] for uri in content_uris]
        self.store.remove_sources(ids)

    @staticmethod
    def _item(source):
        return {
            'albumartist': source.get('author') or ('Podcast' if source['kind'] == KIND_PODCAST else 'Stream'),
            'album': source['name'],
            'provider': PROVIDER,
            'content_uri': content_uri(source['kind'], source['id']),
            'cover_url': source.get('image') or None,
            'content_type': source['kind'],
        }

    def list_items(self, content_types=None):
        selected = None if content_types is None else set(content_types)
        return [
            self._item(source) for source in self.store.sources()
            if selected is None or source['kind'] in selected
        ]

    # --- episodes ------------------------------------------------------------------------------

    @staticmethod
    def _cacheable(episodes):
        return [{key: episode[key] for key in ('title', 'date', 'url', 'duration', 'summary')}
                for episode in episodes]

    def _source_for_uri(self, uri):
        kind, sid = parse_content_uri(uri)
        source = self.store.get_source(sid)
        if source is None:
            raise WebError('This podcast or stream is not in the library (any more).', 'unknown_source')
        return source

    def episodes(self, source, refresh=False):
        """Episodes of a podcast, newest first. Falls back to the cached list when offline"""
        sid = source['id']
        cached = self.store.cache(sid)
        if cached and not refresh and time.time() - cached['fetched'] < CACHE_TTL:
            return cached['episodes']
        try:
            _, content = self._fetch(source['url'])
            episodes = self._cacheable(parse_feed(content)['episodes'])
        except WebError as error:
            if cached:
                logger.warning(f"Using cached episodes of '{source['name']}': {error}")
                return cached['episodes']
            raise
        self.store.set_cache(sid, episodes)
        return episodes

    def _song(self, source, episode):
        local = self.local_file(episode['url'])
        return {
            'album': source['name'],
            'artist': source.get('author') or source['name'],
            'duration': float(episode.get('duration') or 0),
            'file': episode['url'],
            'provider': PROVIDER,
            'title': episode['title'],
            'track': '',
            'cover_url': source.get('image') or None,
            'date': episode.get('date', ''),
            'summary': episode.get('summary', ''),
            'downloadable': source['kind'] == KIND_PODCAST,
            'downloaded': local is not None,
        }

    def list_songs(self, uri):
        source = self._source_for_uri(uri)
        if source['kind'] == KIND_STREAM:
            return [{
                'album': source['name'], 'artist': source['name'], 'duration': 0.0,
                'file': source['url'], 'provider': PROVIDER, 'title': source['name'],
                'track': '', 'cover_url': None, 'downloadable': False, 'downloaded': False,
            }]
        return [self._song(source, episode) for episode in self.episodes(source)]

    def find_song(self, url):
        for source in self.store.sources():
            if source['kind'] == KIND_STREAM and source['url'] == url:
                return self.list_songs(content_uri(KIND_STREAM, source['id']))[0]
            cached = self.store.cache(source['id'])
            for episode in (cached or {}).get('episodes', []):
                if episode['url'] == url:
                    return self._song(source, episode)
        raise WebError('This episode is not in the library.', 'unknown_song')

    def search(self, query):
        """Podcasts, streams and episodes (title or summary) matching ``query`` in all subscriptions"""
        needle = (query or '').strip().lower()
        if not needle:
            return []
        results = []
        for source in self.store.sources():
            item = self._item(source)
            if needle in source['name'].lower():
                results.append({'type': 'source', 'item': item})
            if source['kind'] != KIND_PODCAST:
                continue
            try:
                episodes = self.episodes(source)
            except WebError as error:
                logger.warning(f"Search skips '{source['name']}': {error}")
                continue
            for episode in episodes:
                if needle in episode['title'].lower() or needle in episode.get('summary', '').lower():
                    results.append({
                        'type': 'episode', 'item': item,
                        'song': self._song(source, episode),
                    })
        return results

    # --- playback ------------------------------------------------------------------------------

    def local_file(self, url):
        """Relative path (to the music library) of the offline copy of an episode, if present"""
        relative = self.store.download_path(url)
        if relative and (Path(self._music_library_path()) / relative).is_file():
            return relative
        return None

    def playable(self, url):
        return self.local_file(url) or url

    def playlist_for(self, uri):
        """What to hand to the player for a whole podcast or stream: offline copies are preferred"""
        source = self._source_for_uri(uri)
        if source['kind'] == KIND_STREAM:
            return [source['url']]
        return [self.playable(episode['url']) for episode in self.episodes(source)[:MAX_PLAYLIST]]

    # --- offline copies ------------------------------------------------------------------------

    def download(self, uri, urls=None, latest=None):
        """Queue episodes for download; ``urls`` selects episodes, ``latest`` the newest N, else all"""
        source = self._source_for_uri(uri)
        if source['kind'] != KIND_PODCAST:
            raise WebError('Live streams cannot be saved.', 'not_downloadable')
        episodes = self.episodes(source)
        if urls is not None:
            wanted = set(urls)
            episodes = [e for e in episodes if e['url'] in wanted]
        elif latest:
            episodes = episodes[:int(latest)]
        queued = 0
        with self._download_lock:
            queued_urls = {task[1]['url'] for task in self._queue}
            for episode in episodes:
                if self.local_file(episode['url']) or episode['url'] in queued_urls:
                    continue
                self._queue.append((source, episode))
                queued += 1
            if queued and (self._worker is None or not self._worker.is_alive()):
                self._completed = 0
                self._failed = []
                self._worker = threading.Thread(target=self._run_downloads, name='WebDownloads', daemon=True)
                self._worker.start()
        return {'queued': queued}

    def delete_downloads(self, urls):
        """Delete offline copies saved by the Phoniebox. Entries whose file is already gone are just forgotten.

        Only files that are recorded as downloads and lie inside the music library are ever removed.
        """
        library = Path(self._music_library_path()).resolve()
        removed = missing = 0
        for url in urls:
            relative = self.store.download_path(url)
            if not relative:
                continue
            target = (library / relative).resolve()
            if target.is_relative_to(library) and target.is_file():
                target.unlink()
                removed += 1
                self._prune_empty_folders(target.parent, library)
            else:
                missing += 1
            self.store.forget_download(url)
        if removed and self._update_callback:
            try:
                self._update_callback()
            except Exception as error:
                logger.warning(f'Could not refresh the music library: {error}')
        return {'removed': removed, 'missing': missing}

    @staticmethod
    def _prune_empty_folders(folder, library):
        """Remove the show folder (and ``Podcasts``) once nothing but our own leftovers is in it"""
        stop = library
        while folder != stop and folder.is_relative_to(library / DOWNLOAD_FOLDER):
            try:
                folder.rmdir()
            except OSError:
                return
            folder = folder.parent

    def downloads(self):
        with self._download_lock:
            return {
                'active': dict(self._progress) if self._progress else None,
                'queued': len(self._queue),
                'completed': self._completed,
                'failed': list(self._failed),
            }

    def cancel_downloads(self):
        with self._download_lock:
            self._queue.clear()

    def _run_downloads(self):
        while True:
            with self._download_lock:
                if not self._queue:
                    self._progress = None
                    break
                source, episode = self._queue.popleft()
                self._progress = {'title': episode['title'], 'podcast': source['name'], 'done': 0, 'total': 0}
            try:
                self._download_episode(source, episode)
                with self._download_lock:
                    self._completed += 1
            except Exception as error:  # one failing episode must not stop the others
                logger.warning(f"Download of '{episode['title']}' failed: {error}")
                with self._download_lock:
                    self._failed.append({'title': episode['title'], 'error': str(error)})
        if self._completed and self._update_callback:
            try:
                self._update_callback()
            except Exception as error:
                logger.warning(f'Could not refresh the music library: {error}')

    def _download_episode(self, source, episode):
        library = Path(self._music_library_path())
        folder = library / DOWNLOAD_FOLDER / safe_name(source['name'], 'Podcast')
        name = episode_filename(episode)
        target = folder / name
        if target.exists():
            # Same date and title but another file: keep both
            target = folder / f"{target.stem} ({source_id(episode['url'])[:4]}){target.suffix}"
        relative = str(target.relative_to(library))

        os.makedirs(folder, mode=0o777, exist_ok=True)
        part = target.with_name(target.name + '.part')
        try:
            response = self.session.get(
                episode['url'], stream=True, timeout=(10, 30),
                headers={'User-Agent': 'Phoniebox'},
            )
        except requests.RequestException as error:
            raise WebError('Could not reach the server. Is the Phoniebox connected to the internet?') from error
        with response:
            if response.status_code != 200:
                raise WebError(f'HTTP status {response.status_code}')
            total = int(response.headers.get('Content-Length') or 0)
            free = _free_bytes(folder)
            if free is not None and free - total < MIN_FREE_BYTES:
                raise WebError('Not enough free disk space.', 'disk_full')
            with self._download_lock:
                self._progress['total'] = total
            try:
                with open(part, 'wb') as handle:
                    for chunk in response.iter_content(256 * 1024):
                        handle.write(chunk)
                        with self._download_lock:
                            self._progress['done'] += len(chunk)
            except OSError as error:
                part.unlink(missing_ok=True)
                if error.errno == errno.ENOSPC:
                    raise WebError('Not enough free disk space.', 'disk_full') from error
                raise
            except requests.RequestException as error:
                part.unlink(missing_ok=True)
                raise WebError('The download was interrupted.') from error
        os.replace(part, target)
        os.chmod(target, 0o666)
        self.store.set_download(episode['url'], relative)


def _free_bytes(path):
    try:
        stat = os.statvfs(path)
    except OSError:
        return None
    return stat.f_bavail * stat.f_frsize
