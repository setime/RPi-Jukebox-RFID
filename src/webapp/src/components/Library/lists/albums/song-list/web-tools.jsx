import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Checkbox,
  FormControlLabel,
  LinearProgress,
  TextField,
  Typography,
} from '@mui/material';

import DeleteIcon from '@mui/icons-material/Delete';
import DownloadIcon from '@mui/icons-material/Download';

import {
  cancelWebDownloads,
  downloadWebEpisodes,
  getWebDownloads,
} from '../../../../../utils/web-api';

const POLL_INTERVAL = 2000;

const isBusy = (status) => Boolean(status && (status.active || status.queued > 0));

/**
 * Offline copies of podcast episodes: starts downloads, follows their progress and calls
 * `onFinished` once the queue is empty so the list can show what is saved.
 */
const useWebDownloads = (contentUri, onFinished, enabled = true) => {
  const [status, setStatus] = useState(null);
  const [pending, setPending] = useState(() => new Set());
  const [error, setError] = useState('');
  const [polling, setPolling] = useState(enabled);
  const onFinishedRef = useRef(onFinished);
  onFinishedRef.current = onFinished;

  useEffect(() => {
    if (!enabled || !polling) return undefined;
    let isCurrent = true;
    const poll = async () => {
      try {
        const next = await getWebDownloads();
        if (!isCurrent) return;
        setStatus(next);
        if (!isBusy(next)) {
          setPolling(false);
          setPending((urls) => {
            if (urls.size > 0) onFinishedRef.current?.();
            return new Set();
          });
        }
      }
      catch {
        if (isCurrent) setPolling(false);
      }
    };
    poll();
    const timer = setInterval(poll, POLL_INTERVAL);
    return () => {
      isCurrent = false;
      clearInterval(timer);
    };
  }, [enabled, polling]);

  const start = useCallback(async (options, urls) => {
    setError('');
    try {
      await downloadWebEpisodes(contentUri, options);
      setPending((current) => new Set([...current, ...(urls || [])]));
      setPolling(true);
    }
    catch (requestError) {
      setError(requestError.message);
    }
  }, [contentUri]);

  const cancel = useCallback(async () => {
    try {
      await cancelWebDownloads();
    }
    catch (requestError) {
      setError(requestError.message);
    }
  }, []);

  return { cancel, error, pending, start, status };
};

const percent = (active) => (
  active?.total ? Math.min(100, Math.round((active.done / active.total) * 100)) : null
);

const WebEpisodeTools = ({
  disabled,
  downloads,
  filter,
  onFilterChange,
  onDeleteSaved,
  onSaveSelected,
  onSelectAll,
  saveableCount = 0,
  savedCount = 0,
  selectedCount = 0,
  songCount,
}) => {
  const { t } = useTranslation();
  const { status } = downloads;
  const busy = isBusy(status);
  const progress = percent(status?.active);

  return (
    <Box sx={{ padding: '0 8px', width: '100%' }}>
      <TextField
        fullWidth
        label={t('library.web.episodes.search')}
        margin="dense"
        onChange={(event) => onFilterChange(event.target.value)}
        size="small"
        type="search"
        value={filter}
      />
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, marginTop: 1 }}>
        <Button
          disabled={disabled || busy}
          onClick={() => downloads.start({ latest: 5 })}
          startIcon={<DownloadIcon />}
          sx={{ minHeight: 44 }}
          variant="outlined"
        >
          {t('library.web.episodes.save-latest', { count: 5 })}
        </Button>
        <Button
          disabled={disabled || busy}
          onClick={() => downloads.start({})}
          startIcon={<DownloadIcon />}
          sx={{ minHeight: 44 }}
          variant="outlined"
        >
          {t('library.web.episodes.save-all', { count: songCount })}
        </Button>
        {busy &&
          <Button onClick={downloads.cancel} sx={{ minHeight: 44 }}>
            {t('general.buttons.cancel')}
          </Button>
        }
      </Box>
      <Box sx={{ alignItems: 'center', display: 'flex', flexWrap: 'wrap', gap: 1, marginTop: 1 }}>
        <FormControlLabel
          control={
            <Checkbox
              checked={saveableCount > 0 && selectedCount >= saveableCount}
              disabled={saveableCount === 0}
              indeterminate={selectedCount > 0 && selectedCount < saveableCount}
              onChange={onSelectAll}
            />
          }
          label={t('library.web.episodes.select-all', { count: saveableCount })}
          sx={{ marginLeft: 0 }}
        />
        <Button
          disabled={selectedCount === 0 || busy}
          onClick={onSaveSelected}
          startIcon={<DownloadIcon />}
          sx={{ minHeight: 44 }}
          variant="contained"
        >
          {t('library.web.episodes.save-selected', { count: selectedCount })}
        </Button>
        {savedCount > 0 &&
          <Button
            color="error"
            disabled={busy}
            onClick={onDeleteSaved}
            startIcon={<DeleteIcon />}
            sx={{ minHeight: 44 }}
          >
            {t('library.web.episodes.delete-saved', { count: savedCount })}
          </Button>
        }
      </Box>
      {downloads.error &&
        <Alert severity="error" sx={{ marginTop: 1 }}>{downloads.error}</Alert>
      }
      {busy &&
        <Box sx={{ marginTop: 1 }}>
          <Typography variant="body2">
            {t('library.web.episodes.saving', {
              title: status.active?.title || '…',
              queued: status.queued,
            })}
          </Typography>
          <LinearProgress
            value={progress ?? 0}
            variant={progress === null ? 'indeterminate' : 'determinate'}
          />
        </Box>
      }
      {!busy && status?.failed?.length > 0 &&
        <Alert severity="warning" sx={{ marginTop: 1 }}>
          {t('library.web.episodes.failed', {
            count: status.failed.length,
            reason: status.failed[0].error,
          })}
        </Alert>
      }
    </Box>
  );
};

export { isBusy, useWebDownloads };
export default WebEpisodeTools;
