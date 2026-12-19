import { memo } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Checkbox,
  CircularProgress,
  IconButton,
  ListItem,
  ListItemButton,
  ListItemText,
} from '@mui/material';

import DownloadIcon from '@mui/icons-material/Download';
import DeleteIcon from '@mui/icons-material/Delete';

import { toHHMMSS } from '../../../../../utils/utils';
import request from '../../../../../utils/request'

const SongListItem = ({
  isDownloading = false,
  isSelecting,
  onDelete,
  onDownload,
  onToggleSelected,
  registerMusicToCard,
  selected = false,
  selectable = false,
  song,
}) => {
  const { t } = useTranslation();

  const command = 'play_single';
  const {
    artist,
    date,
    downloaded,
    duration,
    file,
    provider,
    title,
  } = song;

  const playSingle = () => {
    request(command, { song_url: file, provider })
  }

  const registerSongToCard = () => (
    registerMusicToCard(command, { song_url: file, provider })
  );

  return (
    <ListItem
      disablePadding
      secondaryAction={onDownload && !isSelecting &&
        (downloaded
          ? <IconButton
              aria-label={t('library.web.episodes.delete')}
              edge="end"
              onClick={onDelete}
              size="large"
              title={t('library.web.episodes.delete')}
            >
              <DeleteIcon />
            </IconButton>
          : <IconButton
              aria-label={t('library.web.episodes.save')}
              disabled={isDownloading}
              edge="end"
              onClick={onDownload}
              size="large"
              title={t('library.web.episodes.save')}
            >
              {isDownloading ? <CircularProgress size={24} /> : <DownloadIcon />}
            </IconButton>)
      }
    >
      {selectable && !isSelecting &&
        <Checkbox
          checked={selected || Boolean(downloaded)}
          disabled={Boolean(downloaded) || isDownloading}
          onChange={onToggleSelected}
          slotProps={{ input: { 'aria-label': title } }}
          sx={{ marginLeft: 0.5 }}
        />
      }
      <ListItemButton
        role={undefined}
        onClick={() => (isSelecting ? registerSongToCard() : playSingle())}
      >
        <ListItemText
          primary={title || t('library.albums.unknown-title')}
          secondary={[date, artist || t('library.albums.unknown-artist'), duration ? toHHMMSS(duration) : null].filter(Boolean).join(' • ')}
        />
      </ListItemButton>
    </ListItem>
  );
}

export default memo(SongListItem);
