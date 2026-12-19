"""Player backend for the web source: catalog from WebService, playback by MPD"""

import logging


logger = logging.getLogger('jb.player.web')


class WebPlayer:
    """Podcasts and streams: this backend only knows the catalog, MPD does the playing.

    Everything that is not catalog related (pause, next, volume, status, ...) is forwarded to MPD, so the
    player controls behave the same no matter where the music comes from.
    """

    def __init__(self, service, mpd_backend):
        self.service = service
        self._mpd = mpd_backend

    def __getattr__(self, name):
        # Only called for attributes not defined here
        return getattr(self._mpd, name)

    def library_source(self):
        return {
            'id': 'web',
            'label': 'Web',
            'views': [
                {'id': 'podcasts', 'label': 'Podcasts', 'kind': 'items', 'content_types': ['podcast']},
                {'id': 'streams', 'label': 'Streams', 'kind': 'items', 'content_types': ['stream']},
            ],
        }

    def list_albums(self):
        return []

    def list_library_items(self, content_types=None):
        return self.service.list_items(content_types)

    def list_songs_by_artist_and_album(self, albumartist, album, content_uri=None):
        return self.service.list_songs(content_uri)

    def get_song_by_url(self, song_url):
        return [self.service.find_song(song_url)]

    def get_single_coverart(self, song_url):
        return self.service.find_song(song_url).get('cover_url')

    def get_album_coverart(self, albumartist, album, content_uri=None):
        songs = self.service.list_songs(content_uri) if content_uri else []
        return songs[0].get('cover_url') if songs else None

    def play_single(self, song_url):
        self._mpd.play_single(self.service.playable(song_url))

    def play_album(self, albumartist, album, content_uri=None):
        self._mpd.play_uris(self.service.playlist_for(content_uri))

    def exit(self):
        # MPD is shut down by its own backend
        return []
