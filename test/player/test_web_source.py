from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from components.player.backends.web import WebPlayer
from components.player.web import (
    KIND_PODCAST, KIND_STREAM, WebError, WebLibraryStore, WebService,
    episode_filename, parse_content_uri, parse_duration, parse_feed, safe_name,
)

FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" version="2.0"><channel>
<title>Ohrenb\xc3\xa4r</title><itunes:author>RBB</itunes:author>
<itunes:image href="https://img/cover.jpg"/>
<item><title>Wolle: Ein/Zwei?</title><pubDate>Sat, 19 Dec 2026 10:00:00 +0100</pubDate>
<enclosure url="https://cdn/ep2.mp3?x=1" type="audio/mpeg"/><itunes:duration>01:02:03</itunes:duration>
<description>&lt;p&gt;Wolle und der Schnee&lt;/p&gt;</description></item>
<item><title>Alt</title><pubDate>Sat, 12 Dec 2026 10:00:00 +0100</pubDate>
<enclosure url="https://cdn/ep1.mp3"/><itunes:duration>90</itunes:duration></item>
<item><title>No audio</title></item>
</channel></rss>"""


class FakeResponse:
    def __init__(self, content=b'', status=200, content_type='application/rss+xml', chunks=None):
        self.content = content
        self.status_code = status
        self.headers = {'Content-Type': content_type, 'Content-Length': str(len(content))}
        self._chunks = chunks

    def iter_content(self, size):
        yield from (self._chunks or [self.content])

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        outcome = self.routes[url]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def library(tmp_path):
    path = tmp_path / 'music'
    path.mkdir()
    return path


def make_service(tmp_path, library, routes, update=None):
    store = WebLibraryStore(tmp_path / 'web.json')
    return WebService(store, lambda: str(library), update_callback=update, session=FakeSession(routes))


def wait_for_downloads(service):
    if service._worker:
        service._worker.join(5)
    assert not service._worker.is_alive()


# --- parsing ---------------------------------------------------------------------------------

def test_parse_feed_extracts_show_and_episodes():
    feed = parse_feed(FEED)

    assert (feed['title'], feed['author'], feed['image']) == ('Ohrenbär', 'RBB', 'https://img/cover.jpg')
    assert [e['title'] for e in feed['episodes']] == ['Wolle: Ein/Zwei?', 'Alt']  # item without audio skipped
    assert feed['episodes'][0]['date'] == '2026-12-19'
    assert feed['episodes'][0]['duration'] == 3723
    assert feed['episodes'][0]['summary'] == 'Wolle und der Schnee'


def test_parse_feed_rejects_non_feeds_and_entity_bombs():
    with pytest.raises(WebError, match='not a podcast feed'):
        parse_feed(b'<html><body>hi</body></html>')
    with pytest.raises(WebError, match='not a podcast feed'):
        parse_feed(b'not xml at all')
    with pytest.raises(WebError, match='entities'):
        parse_feed(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>')


def test_helpers():
    assert parse_duration('1:02:03') == 3723
    assert parse_duration('90') == 90
    assert parse_duration('x') == 0 and parse_duration(None) == 0
    assert safe_name('A/B: C?*', 'x') == 'A B C'
    assert safe_name('///', 'fallback') == 'fallback'
    assert parse_content_uri('web:podcast:abc') == ('podcast', 'abc')
    with pytest.raises(WebError):
        parse_content_uri('spotify:album:1')


def test_episode_filename_is_readable_and_keeps_extension():
    episode = {'title': 'Wolle: Ein/Zwei?', 'date': '2026-12-19', 'url': 'https://cdn/a/ep.M4A?x=1'}
    assert episode_filename(episode) == '2026-12-19 - Wolle Ein Zwei.m4a'
    assert episode_filename({'title': 'T', 'date': '', 'url': 'https://cdn/stream'}) == 'T.mp3'


# --- subscriptions -----------------------------------------------------------------------------

def test_add_podcast_detects_kind_and_uses_feed_title(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})

    item = service.add_source('https://x/feed.xml')

    assert item['album'] == 'Ohrenbär' and item['content_type'] == KIND_PODCAST
    assert item['provider'] == 'web' and item['cover_url'] == 'https://img/cover.jpg'
    assert service.list_items(['podcast']) == [item]
    assert service.list_items(['stream']) == []
    assert service.add_source('https://x/feed.xml') == item  # no duplicates


def test_add_stream_by_content_type_and_custom_name(tmp_path, library):
    service = make_service(tmp_path, library, {
        'https://x/live.mp3': FakeResponse(content_type='audio/mpeg')})

    item = service.add_source('https://x/live.mp3', name='Radio Kakadu')

    assert item['content_type'] == KIND_STREAM and item['album'] == 'Radio Kakadu'
    assert service.list_songs(item['content_uri'])[0]['file'] == 'https://x/live.mp3'


@pytest.mark.parametrize('url', ['ftp://x/y', 'not a url', '', 'https://'])
def test_invalid_urls_are_rejected(tmp_path, library, url):
    with pytest.raises(WebError, match='valid'):
        make_service(tmp_path, library, {}).add_source(url)


def test_offline_and_bad_sources_give_clear_errors(tmp_path, library):
    service = make_service(tmp_path, library, {
        'https://x/off': requests.ConnectionError('no route'),
        'https://x/404': FakeResponse(status=404),
        'https://x/html': FakeResponse(b'<html></html>', content_type='text/html'),
        'https://x/stream': FakeResponse(content_type='audio/mpeg'),
    })
    with pytest.raises(WebError, match='connected to the internet'):
        service.add_source('https://x/off')
    with pytest.raises(WebError, match='404'):
        service.add_source('https://x/404')
    with pytest.raises(WebError, match='not a podcast feed'):
        service.add_source('https://x/html')
    with pytest.raises(WebError, match='audio stream'):
        service.add_source('https://x/stream', kind='podcast')
    assert service.list_items() == []


def test_remove_sources(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    item = service.add_source('https://x/feed.xml')

    service.remove_sources([item['content_uri']])

    assert service.list_items() == []
    reloaded = WebLibraryStore(tmp_path / 'web.json')
    assert reloaded.sources() == []


def test_subscriptions_survive_a_restart(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    item = service.add_source('https://x/feed.xml')

    again = make_service(tmp_path, library, {})
    assert again.list_items() == [item]


# --- episodes, search, offline browsing ----------------------------------------------------------

def test_episode_list_falls_back_to_cache_when_offline(tmp_path, library, monkeypatch):
    routes = {'https://x/feed.xml': FakeResponse(FEED)}
    service = make_service(tmp_path, library, routes)
    item = service.add_source('https://x/feed.xml')
    monkeypatch.setattr('components.player.web.CACHE_TTL', 0)  # force a refresh attempt
    routes['https://x/feed.xml'] = requests.ConnectionError('offline')

    songs = service.list_songs(item['content_uri'])

    assert [s['title'] for s in songs] == ['Wolle: Ein/Zwei?', 'Alt']
    assert songs[0]['downloadable'] and not songs[0]['downloaded']


def test_unreachable_podcast_without_cache_raises(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': requests.ConnectionError('x')})
    service.store.add_source({'id': 'abc', 'kind': 'podcast', 'name': 'N', 'url': 'https://x/feed.xml'})
    with pytest.raises(WebError, match='connected to the internet'):
        service.list_songs('web:podcast:abc')


def test_search_finds_shows_and_episodes(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    service.add_source('https://x/feed.xml')

    by_title = service.search('schnee')  # only in the summary of one episode
    by_show = service.search('ohrenb')
    nothing = service.search('xyz')

    assert [r['type'] for r in by_title] == ['episode']
    assert by_title[0]['song']['title'] == 'Wolle: Ein/Zwei?'
    assert [r['type'] for r in by_show] == ['source']
    assert nothing == [] and service.search('  ') == []


# --- playing -----------------------------------------------------------------------------------

def test_playlist_prefers_offline_copies(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    item = service.add_source('https://x/feed.xml')
    (library / 'Podcasts' / 'Ohrenbär').mkdir(parents=True)
    (library / 'Podcasts' / 'Ohrenbär' / 'a.mp3').write_text('x')
    service.store.set_download('https://cdn/ep2.mp3?x=1', 'Podcasts/Ohrenbär/a.mp3')

    assert service.playlist_for(item['content_uri']) == ['Podcasts/Ohrenbär/a.mp3', 'https://cdn/ep1.mp3']
    assert service.playable('https://cdn/ep1.mp3') == 'https://cdn/ep1.mp3'
    # a deleted offline copy falls back to streaming
    (library / 'Podcasts' / 'Ohrenbär' / 'a.mp3').unlink()
    assert service.playable('https://cdn/ep2.mp3?x=1') == 'https://cdn/ep2.mp3?x=1'


def test_web_player_catalog_and_delegation(tmp_path, library):
    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    item = service.add_source('https://x/feed.xml')
    mpd = SimpleNamespace(pause=Mock(), play_single=Mock(), play_uris=Mock(), set_active=Mock())
    player = WebPlayer(service, mpd)

    assert player.library_source()['id'] == 'web'
    assert [v['id'] for v in player.library_source()['views']] == ['podcasts', 'streams']
    assert player.list_albums() == []  # must not duplicate MPD's albums
    assert player.list_library_items(['podcast']) == [item]
    assert player.get_album_coverart('a', 'b', item['content_uri']) == 'https://img/cover.jpg'

    player.pause(1)                      # forwarded to MPD
    mpd.pause.assert_called_once_with(1)
    player.set_active(True)
    mpd.set_active.assert_called_once_with(True)
    player.play_single('https://cdn/ep1.mp3')
    mpd.play_single.assert_called_once_with('https://cdn/ep1.mp3')
    player.play_album('Ohrenbär', 'Ohrenbär', item['content_uri'])
    mpd.play_uris.assert_called_once_with(['https://cdn/ep2.mp3?x=1', 'https://cdn/ep1.mp3'])
    assert player.exit() == []


# --- offline copies ----------------------------------------------------------------------------

def feed_with_audio(library_tmp, tmp_path, update=None):
    routes = {
        'https://x/feed.xml': FakeResponse(FEED),
        'https://cdn/ep2.mp3?x=1': FakeResponse(b'AAAA', chunks=[b'AA', b'AA'], content_type='audio/mpeg'),
        'https://cdn/ep1.mp3': FakeResponse(b'BB', content_type='audio/mpeg'),
    }
    service = make_service(tmp_path, library_tmp, routes, update)
    return service, service.add_source('https://x/feed.xml'), routes


def test_download_saves_into_a_meaningful_folder_structure(tmp_path, library):
    update = Mock()
    service, item, _ = feed_with_audio(library, tmp_path, update)

    assert service.download(item['content_uri'], latest=1) == {'queued': 1}
    wait_for_downloads(service)

    target = library / 'Podcasts' / 'Ohrenbär' / '2026-12-19 - Wolle Ein Zwei.mp3'
    assert target.read_bytes() == b'AAAA'
    assert not list(target.parent.glob('*.part'))
    assert service.downloads() == {'active': None, 'queued': 0, 'completed': 1, 'failed': []}
    assert service.list_songs(item['content_uri'])[0]['downloaded'] is True
    update.assert_called_once()  # the music library is refreshed once the queue is empty


def test_download_all_skips_existing_and_reports_failures(tmp_path, library):
    service, item, routes = feed_with_audio(library, tmp_path)
    service.download(item['content_uri'], urls=['https://cdn/ep2.mp3?x=1'])
    wait_for_downloads(service)
    routes['https://cdn/ep1.mp3'] = FakeResponse(status=500)

    result = service.download(item['content_uri'])
    wait_for_downloads(service)

    assert result == {'queued': 1}  # the first one is already there
    status = service.downloads()
    assert status['completed'] == 0 and status['failed'][0]['title'] == 'Alt'
    assert 'HTTP status 500' in status['failed'][0]['error']


def test_download_refuses_streams_and_full_disk(tmp_path, library, monkeypatch):
    service = make_service(tmp_path, library, {
        'https://x/live.mp3': FakeResponse(content_type='audio/mpeg')})
    stream = service.add_source('https://x/live.mp3')
    with pytest.raises(WebError, match='cannot be saved'):
        service.download(stream['content_uri'])

    service, item, _ = feed_with_audio(library, tmp_path)
    monkeypatch.setattr('components.player.web._free_bytes', lambda path: 10)
    service.download(item['content_uri'], latest=1)
    wait_for_downloads(service)
    assert 'free disk space' in service.downloads()['failed'][0]['error']
    assert not list((library / 'Podcasts').rglob('*.mp3'))


def test_downloaded_names_with_same_title_do_not_overwrite(tmp_path, library):
    service, item, routes = feed_with_audio(library, tmp_path)
    folder = library / 'Podcasts' / 'Ohrenbär'
    folder.mkdir(parents=True)
    (folder / '2026-12-19 - Wolle Ein Zwei.mp3').write_text('other file')

    service.download(item['content_uri'], latest=1)
    wait_for_downloads(service)

    assert (folder / '2026-12-19 - Wolle Ein Zwei.mp3').read_text() == 'other file'
    assert len(list(folder.glob('*.mp3'))) == 2


def test_coordinator_routes_web_content_to_mpd_playback(tmp_path, library):
    from components.player.coordinator import PlayerCoordinator

    service = make_service(tmp_path, library, {'https://x/feed.xml': FakeResponse(FEED)})
    item = service.add_source('https://x/feed.xml')
    mpd = SimpleNamespace(
        stop=Mock(), exit=Mock(), pause=Mock(), play_uris=Mock(), set_active=Mock(),
        list_albums=Mock(return_value=[{'album': 'Local'}]),
    )
    coordinator = PlayerCoordinator()
    coordinator.register_backend('mpd', mpd)
    coordinator.register_backend('web', WebPlayer(service, mpd))

    coordinator.play_album('Ohrenbär', 'Ohrenbär', item['content_uri'], 'web')

    assert coordinator.get_active_backend() == 'web'
    mpd.play_uris.assert_called_once()
    coordinator.pause()
    mpd.pause.assert_called_once_with(1)
    assert coordinator.list_albums() == [{'album': 'Local'}]  # not duplicated by the web source
    assert [s['id'] for s in coordinator.list_library_sources()] == ['web']
    assert coordinator.list_library_items(provider='web') == [item]


# --- deleting offline copies -----------------------------------------------------------------------

def downloaded_service(tmp_path, library, update=None):
    service, item, routes = feed_with_audio(library, tmp_path, update)
    service.download(item['content_uri'])
    wait_for_downloads(service)
    return service, item


def test_delete_removes_the_file_and_the_empty_show_folder(tmp_path, library):
    update = Mock()
    service, item = downloaded_service(tmp_path, library)
    service._update_callback = update
    folder = library / 'Podcasts' / 'Ohrenbär'
    assert len(list(folder.glob('*.mp3'))) == 2

    assert service.delete_downloads(['https://cdn/ep2.mp3?x=1']) == {'removed': 1, 'missing': 0}
    assert len(list(folder.glob('*.mp3'))) == 1
    assert service.local_file('https://cdn/ep2.mp3?x=1') is None
    assert service.list_songs(item['content_uri'])[0]['downloaded'] is False
    update.assert_called_once()

    service.delete_downloads(['https://cdn/ep1.mp3'])
    assert not (library / 'Podcasts').exists()  # empty show and Podcasts folders are cleaned up
    assert library.exists()


def test_delete_keeps_the_folder_when_other_files_are_in_it(tmp_path, library):
    service, _ = downloaded_service(tmp_path, library)
    folder = library / 'Podcasts' / 'Ohrenbär'
    (folder / 'mine.mp3').write_text('user file')

    service.delete_downloads(['https://cdn/ep2.mp3?x=1', 'https://cdn/ep1.mp3'])

    assert [p.name for p in folder.iterdir()] == ['mine.mp3']


def test_delete_forgets_files_that_are_already_gone(tmp_path, library):
    service, _ = downloaded_service(tmp_path, library)
    for mp3 in (library / 'Podcasts').rglob('*.mp3'):
        mp3.unlink()

    assert service.delete_downloads(['https://cdn/ep1.mp3', 'https://never-saved/x.mp3']) == {
        'removed': 0, 'missing': 1}
    assert service.store.download_path('https://cdn/ep1.mp3') is None


def test_delete_never_leaves_the_music_library(tmp_path, library):
    service, _ = downloaded_service(tmp_path, library)
    outside = tmp_path / 'outside.mp3'
    outside.write_text('keep me')
    service.store.set_download('https://evil/x.mp3', '../outside.mp3')

    assert service.delete_downloads(['https://evil/x.mp3']) == {'removed': 0, 'missing': 1}
    assert outside.read_text() == 'keep me'
