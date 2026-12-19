import { memo, useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

import {
  CircularProgress,
  Grid,
  List,
  Typography,
} from '@mui/material';

import request from '../../../../../utils/request';

import SongListHeader from './song-list-header';
import SongListHeadline from './song-list-headline';
import SongListControls from './song-list-controls';
import SongListItem from './song-list-item';
import WebEpisodeTools, { useWebDownloads } from './web-tools';

const SongList = ({
  isSelecting,
  provider: providerProperty,
  registerMusicToCard,
  view: viewProperty,
}) => {
  const { t } = useTranslation();
  const { artist, album, provider: routeProvider, view: routeView } = useParams();
  const [searchParams] = useSearchParams();
  const provider = providerProperty || routeProvider || 'mpd';
  const view = viewProperty || routeView || 'albums';
  const contentUri = searchParams.get('content_uri') || undefined;
  const [songs, setSongs] = useState([]);
  const [error, setError] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  const [filter, setFilter] = useState('');
  const [batchMode, setBatchMode] = useState(false);
  const [selectedUrls, setSelectedUrls] = useState(() => new Set());
  const [reloadNumber, setReloadNumber] = useState(0);
  const isWeb = provider === 'web';
  const isPodcast = isWeb && contentUri?.startsWith('web:podcast:');
  const reloadSongs = useCallback(() => setReloadNumber((value) => value + 1), []);
  const downloads = useWebDownloads(contentUri, reloadSongs, isPodcast);

  useEffect(() => {
    const getSongList = async () => {
      if (reloadNumber === 0) setIsLoading(true);
      const { result, error } = await request(
        'songList',
        {
          album: decodeURIComponent(album),
          albumartist: decodeURIComponent(artist),
          content_uri: contentUri,
          provider,
        }
      );
      setIsLoading(false);

      if(result) {
        setSongs(result);
      }
      if(error) setError(error);
    }

    getSongList();
  }, [album, artist, contentUri, provider, reloadNumber]);

  const isSaveable = (song) => !song.downloaded && !downloads.pending.has(song.file);

  const toggleBatch = () => {
    setBatchMode((value) => !value);
    setSelectedUrls(new Set());
  };

  const toggleSelected = (url) => setSelectedUrls((urls) => {
    const next = new Set(urls);
    if (next.has(url)) next.delete(url);
    else next.add(url);
    return next;
  });

  const saveSelected = async () => {
    const urls = [...selectedUrls];
    setBatchMode(false);
    setSelectedUrls(new Set());
    await downloads.start({ urls }, urls);
  };

  const visibleSongs = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    if (!needle) return songs;
    return songs.filter(({ title = '', summary = '' }) => (
      title.toLowerCase().includes(needle) || summary.toLowerCase().includes(needle)
    ));
  }, [filter, songs]);
  const saveableVisible = visibleSongs.filter(isSaveable);

  return (
    <Grid container id="song-list" size={12}>
      <SongListHeader provider={provider} view={view} />
      <SongListHeadline
        album={decodeURIComponent(album)}
        artist={decodeURIComponent(artist)}
      />
      <SongListControls
        album={decodeURIComponent(album)}
        albumartist={decodeURIComponent(artist)}
        contentUri={contentUri}
        disabled={songs.length === 0}
        isSelecting={isSelecting}
        provider={provider}
        registerMusicToCard={registerMusicToCard}
      />
      {isPodcast &&
        <WebEpisodeTools
          batchMode={batchMode}
          disabled={songs.length === 0}
          downloads={downloads}
          filter={filter}
          onFilterChange={setFilter}
          onSaveSelected={saveSelected}
          onSelectAll={() => setSelectedUrls(
            selectedUrls.size >= saveableVisible.length
              ? new Set()
              : new Set(saveableVisible.map(({ file }) => file)),
          )}
          onToggleBatch={toggleBatch}
          saveableCount={saveableVisible.length}
          selectedCount={selectedUrls.size}
          songCount={songs.length}
        />
      }
      <Grid
        container
        size={12}
        spacing={1}
        sx={{
          display: 'flex',
          justifyContent: 'center',
          marginTop: '0'
        }}
      >
        {isLoading
          ? <CircularProgress />
          : <List sx={{ width: '100%' }}>
              {visibleSongs.map(song =>
                <SongListItem
                  key={song.file || song.track}
                  batchMode={batchMode}
                  onDownload={isPodcast ? () => downloads.start({ urls: [song.file] }, [song.file]) : undefined}
                  onToggleSelected={() => toggleSelected(song.file)}
                  selected={selectedUrls.has(song.file)}
                  isDownloading={downloads.pending.has(song.file)}
                  song={song}
                  isSelecting={isSelecting}
                  registerMusicToCard={registerMusicToCard}
                />
              )}
            </List>
        }
        {error &&
          <Typography>{`${t('library.albums.no-songs-in-album')} 🤔`}</Typography>
        }
      </Grid>
    </Grid>
  );
}

export default memo(SongList);
