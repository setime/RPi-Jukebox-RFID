import { memo } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Checkbox,
  CircularProgress,
  IconButton,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
} from '@mui/material';

import DownloadIcon from '@mui/icons-material/Download';
import DownloadDoneIcon from '@mui/icons-material/DownloadDone';

import { toHHMMSS } from '../../../../../utils/utils';
import request from '../../../../../utils/request'

const SongListItem = ({
  batchMode = false,
  isDownloading = false,
  isSelecting,
  onDownload,
  onToggleSelected,
  registerMusicToCard,
  selected = false,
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
      secondaryAction={onDownload && !isSelecting && !batchMode &&
        (downloaded
          ? <DownloadDoneIcon
              aria-label={t('library.web.episodes.saved')}
              color="primary"
              titleAccess={t('library.web.episodes.saved')}
            />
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
      <ListItemButton
        disabled={batchMode && (downloaded || isDownloading)}
        role={undefined}
        onClick={() => {
          if (batchMode) onToggleSelected();
          else if (isSelecting) registerSongToCard();
          else playSingle();
        }}
      >
        {batchMode &&
          <ListItemIcon sx={{ minWidth: 40 }}>
            <Checkbox
              checked={selected || Boolean(downloaded)}
              disableRipple
              edge="start"
              slotProps={{ input: { 'aria-label': title } }}
              tabIndex={-1}
            />
          </ListItemIcon>
        }
        <ListItemText
          primary={title || t('library.albums.unknown-title')}
          secondary={[date, artist || t('library.albums.unknown-artist'), duration ? toHHMMSS(duration) : null].filter(Boolean).join(' • ')}
        />
      </ListItemButton>
    </ListItem>
  );
}

export default memo(SongListItem);
