"""Web source (podcasts and streams): service, player backend and RPC interface"""

import logging

import components.player
import jukebox.cfghandler
import jukebox.plugs as plugs

from .backends.web import WebPlayer
from .web import SUGGESTIONS, WebError, WebLibraryStore, WebService


logger = logging.getLogger('jb.player.web')
cfg = jukebox.cfghandler.get_handler('jukebox')
_service = None


class WebCtrl:
    """RPC interface to manage subscriptions and offline copies (``player.web``)"""

    def __init__(self, service):
        self._service = service

    @plugs.tag
    def list_suggestions(self):
        return SUGGESTIONS

    @plugs.tag
    def add_source(self, url, kind=None, name=None):
        return self._service.add_source(url, kind or None, name)

    @plugs.tag
    def remove_sources(self, content_uris):
        self._service.remove_sources(content_uris)

    @plugs.tag
    def search(self, query):
        return self._service.search(query)

    @plugs.tag
    def download(self, content_uri, urls=None, latest=None):
        return self._service.download(content_uri, urls, latest)

    @plugs.tag
    def delete_downloads(self, urls):
        return self._service.delete_downloads(urls)

    @plugs.tag
    def get_downloads(self):
        return self._service.downloads()

    @plugs.tag
    def cancel_downloads(self):
        self._service.cancel_downloads()


def configure_web(player_ctrl, package):
    """Register the web player backend and its RPC interface"""
    global _service
    enabled = cfg.setndefault('players', 'web', 'enabled', value=True)
    library_file = cfg.setndefault(
        'players', 'web', 'library_file', value='../../shared/settings/web_library.json'
    )
    if not enabled:
        return None
    _service = WebService(
        WebLibraryStore(library_file),
        components.player.get_music_library_path,
        update_callback=player_ctrl.update,
    )
    player_ctrl.register_backend('web', WebPlayer(_service, player_ctrl._get_backend('mpd')))
    plugs.register(WebCtrl(_service), name='web', package=package)
    logger.info('Enabled web source (podcasts and streams)')
    return _service


__all__ = ['WebCtrl', 'WebError', 'configure_web']
