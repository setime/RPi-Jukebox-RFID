import pytest

from jukebox.library import LibraryError
from jukebox.playlistgenerator import PlaylistCollector


def test_pdf_is_excluded_from_folder_content_and_playlist(tmp_path):
    mp3 = tmp_path / 'track.mp3'
    mp3.touch()
    (tmp_path / 'booklet.pdf').touch()

    collector = PlaylistCollector(str(tmp_path))
    collector.parse()
    assert list(collector) == [str(mp3)]

    collector.get_directory_content()
    assert [entry['name'] for entry in collector.playlist] == ['track.mp3']


def test_folder_content_cannot_escape_music_library(tmp_path):
    music = tmp_path / 'music'
    music.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'private.mp3').touch()
    collector = PlaylistCollector(str(music))

    with pytest.raises(LibraryError) as traversal_error:
        collector.get_directory_content('../outside')
    assert traversal_error.value.code == 'invalid_path'

    (music / 'linked').symlink_to(outside, target_is_directory=True)
    with pytest.raises(LibraryError) as symlink_error:
        collector.get_directory_content('linked')
    assert symlink_error.value.code == 'invalid_path'


class FakeResponse:
    def __init__(self, text, status=200, encoding=None):
        self.content = text.encode('utf-8')
        self.status_code = status
        self.encoding = encoding


def collect_podcast(tmp_path, monkeypatch, response):
    import jukebox.playlistgenerator as plg

    (tmp_path / 'show').mkdir(exist_ok=True)
    (tmp_path / 'show' / 'podcast.txt').write_text('https://example.org/feed.xml\n')
    if isinstance(response, Exception):
        def fake_get(url, timeout=None):
            raise response
    else:
        def fake_get(url, timeout=None):
            assert timeout
            return response
    monkeypatch.setattr(plg.requests, 'get', fake_get)
    collector = PlaylistCollector(str(tmp_path))
    collector.parse('show')
    return list(collector)


def test_podcast_feed_on_a_single_line_yields_every_episode(tmp_path, monkeypatch):
    feed = ('<rss><channel><item><enclosure url="https://x/1.mp3" length="1"/></item>'
            '<item><enclosure length="2" type="audio/mpeg" url="https://x/2.mp3"/></item>'
            '<item><enclosure url="https://x/1.mp3"/></item></channel></rss>')
    # no charset in the HTTP header (encoding None) must not crash either
    assert collect_podcast(tmp_path, monkeypatch, FakeResponse(feed, encoding=None)) == [
        'https://x/1.mp3', 'https://x/2.mp3']


def test_offline_podcast_gives_a_clear_error(tmp_path, monkeypatch):
    import requests
    from jukebox.playlistgenerator import PlaylistSourceError

    with pytest.raises(PlaylistSourceError, match='connected to the internet'):
        collect_podcast(tmp_path, monkeypatch, requests.ConnectionError('no route'))


def test_bad_podcast_status_or_empty_feed_is_reported(tmp_path, monkeypatch):
    from jukebox.playlistgenerator import PlaylistSourceError

    with pytest.raises(PlaylistSourceError, match='404'):
        collect_podcast(tmp_path, monkeypatch, FakeResponse('', status=404))
    with pytest.raises(PlaylistSourceError, match='no episodes'):
        collect_podcast(tmp_path, monkeypatch, FakeResponse('<html></html>'))
