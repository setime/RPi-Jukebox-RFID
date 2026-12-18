import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  AlertTitle,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  FormControlLabel,
  MenuItem,
  Stack,
  Switch,
  TextField,
  Typography,
} from '@mui/material';

import request from '../../utils/request';

const EMPTY_FORM = {
  url: '',
  username: '',
  password: '',
  directory: 'Phoniebox',
  verify_tls: true,
  enabled: false,
  interval_hours: 24,
  keep: 10,
};

const formatTime = (seconds) => (seconds ? new Date(seconds * 1000).toLocaleString() : null);

// The socket layer rejects with plain strings; other failures are Error objects
export const errorText = (error) => (typeof error === 'string' ? error : error?.message);

// Backup name: phoniebox-<box>-<YYYYMMDDTHHMMSSZ>.tar.gz
export const backupLabel = (backup) => {
  const match = /-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z\.tar\.gz$/.exec(backup.name);
  if (!match) return backup.name;
  const [, y, mo, d, h, mi, s] = match;
  return new Date(Date.UTC(+y, mo - 1, +d, +h, +mi, +s)).toLocaleString();
};

/**
 * WebDAV connection, schedule and restore.
 * `showSchedule` is false in the setup wizard, where only connecting and restoring make sense.
 */
const BackupPanel = ({ showSchedule = true, onRestored }) => {
  const { t } = useTranslation();
  const [form, setForm] = useState(EMPTY_FORM);
  const [status, setStatus] = useState(null);
  const [backups, setBackups] = useState(null);
  const [selected, setSelected] = useState('');
  const [isBusy, setIsBusy] = useState(true);
  const [error, setError] = useState(null); // { title, message }
  const [info, setInfo] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [isRestored, setIsRestored] = useState(false);

  const applyStatus = useCallback((next) => {
    setStatus(next);
    setForm(current => ({
      ...current,
      url: next.url,
      username: next.username,
      directory: next.directory,
      verify_tls: next.verify_tls,
      enabled: next.enabled,
      interval_hours: next.interval_hours,
      keep: next.keep,
    }));
  }, []);

  useEffect(() => {
    const load = async () => {
      const { result, error: requestError } = await request('getBackupStatus');
      if (requestError) setError({ title: t('settings.backup.load-failed'), message: errorText(requestError) });
      else applyStatus(result);
      setIsBusy(false);
    };
    load();
  }, [applyStatus, t]);

  const run = async (action) => {
    setIsBusy(true);
    setError(null);
    setInfo(null);
    try {
      await action();
    }
    finally {
      setIsBusy(false);
    }
  };

  const call = async (command, args, failure = 'settings.backup.error') => {
    const response = await request(command, args);
    if (response.error) {
      setError({ title: t(failure), message: errorText(response.error) || t('settings.backup.error-unknown') });
      return null;
    }
    return response;
  };

  const save = async (overrides = {}) => {
    const values = { ...form, ...overrides };
    const response = await call('setBackupSettings', {
      url: values.url,
      username: values.username,
      password: values.password || null,
      directory: values.directory,
      verify_tls: values.verify_tls,
      enabled: values.enabled,
      interval_hours: values.interval_hours,
      keep: values.keep,
    }, 'settings.backup.save-failed');
    if (!response) return false;
    applyStatus(response.result);
    setForm(current => ({ ...current, password: '' }));
    return true;
  };

  const onConnect = () => run(async () => {
    if (!(await save())) return;
    const tested = await call('testBackupConnection', undefined, 'settings.backup.connect-failed');
    if (tested) setInfo(t('settings.backup.connected'));
  });

  const onToggleEnabled = (event) => run(async () => {
    const enabled = event.target.checked;
    if (!(await save({ enabled }))) setForm(current => ({ ...current, enabled: !enabled }));
  });

  const onBackupNow = () => run(async () => {
    const response = await call('backupNow', undefined, 'settings.backup.backup-failed');
    if (!response) return;
    setInfo(t('settings.backup.backup-done'));
    const refreshed = await call('getBackupStatus');
    if (refreshed) applyStatus(refreshed.result);
    setBackups(null);
  });

  const onLoadBackups = () => run(async () => {
    if (!(await save())) return;
    const response = await call('listBackups', undefined, 'settings.backup.list-failed');
    if (!response) return;
    setBackups(response.result);
    setSelected(response.result[0]?.name || '');
  });

  const onRestore = () => run(async () => {
    setConfirmOpen(false);
    if (!(await call('restoreBackup', { name: selected, restart: true }, 'settings.backup.restore-failed'))) return;
    setIsRestored(true);
    if (onRestored) onRestored();
  });

  const setField = (name) => (event) => setForm({ ...form, [name]: event.target.value });
  const canConnect = form.url.trim() !== '' && form.username.trim() !== ''
    && (form.password !== '' || status?.password_set);

  return (
    <Box>
      {error && (
        <Alert severity="error" sx={{ marginBottom: 1 }}>
          <AlertTitle>{error.title}</AlertTitle>
          {error.message}
        </Alert>
      )}
      {info && <Alert severity="success" sx={{ marginBottom: 1 }}>{info}</Alert>}
      {isRestored && <Alert severity="info" sx={{ marginBottom: 1 }}>{t('settings.backup.restored')}</Alert>}

      <TextField
        fullWidth
        margin="dense"
        size="small"
        label={t('settings.backup.url-label')}
        helperText={t('settings.backup.url-hint')}
        placeholder="https://cloud.example.com/remote.php/dav/files/me/"
        value={form.url}
        onChange={setField('url')}
      />
      <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
        <TextField
          fullWidth
          margin="dense"
          size="small"
          autoComplete="off"
          label={t('settings.backup.username-label')}
          value={form.username}
          onChange={setField('username')}
        />
        <TextField
          fullWidth
          margin="dense"
          size="small"
          type="password"
          autoComplete="new-password"
          label={t('settings.backup.password-label')}
          helperText={status?.password_set ? t('settings.backup.password-keep') : t('settings.backup.password-hint')}
          value={form.password}
          onChange={setField('password')}
        />
      </Stack>
      <TextField
        fullWidth
        margin="dense"
        size="small"
        label={t('settings.backup.directory-label')}
        value={form.directory}
        onChange={setField('directory')}
      />
      <FormControlLabel
        control={<Switch checked={!form.verify_tls}
          onChange={(event) => setForm({ ...form, verify_tls: !event.target.checked })} />}
        label={t('settings.backup.insecure-tls')}
      />
      <Box>
        <Button onClick={onConnect} disabled={isBusy || !canConnect}>
          {t('settings.backup.connect')}
        </Button>
      </Box>

      {showSchedule && (
        <Box sx={{ marginTop: 2 }}>
          <FormControlLabel
            sx={{ justifyContent: 'space-between', marginLeft: 0, width: '100%' }}
            control={<Switch checked={form.enabled} onChange={onToggleEnabled}
              disabled={isBusy || !status?.url} />}
            label={t('settings.backup.auto-label')}
            labelPlacement="start"
          />
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1}>
            <TextField
              select
              fullWidth
              margin="dense"
              size="small"
              label={t('settings.backup.interval-label')}
              value={form.interval_hours}
              onChange={setField('interval_hours')}
              onBlur={() => status && form.interval_hours !== status.interval_hours && run(save)}
            >
              {(status?.interval_choices || [24]).map(hours => (
                <MenuItem key={hours} value={hours}>{t(`settings.backup.interval-${hours}`)}</MenuItem>
              ))}
            </TextField>
            <TextField
              fullWidth
              margin="dense"
              size="small"
              type="number"
              label={t('settings.backup.keep-label')}
              value={form.keep}
              slotProps={{ htmlInput: { min: 1, max: 100 } }}
              onChange={(event) => setForm({ ...form, keep: Number(event.target.value) })}
              onBlur={() => status && form.keep !== status.keep && run(save)}
            />
          </Stack>
          <Typography variant="body2" color="text.secondary" sx={{ marginTop: 1 }}>
            {status?.last_success
              ? t('settings.backup.last-success', { time: formatTime(status.last_success) })
              : t('settings.backup.never')}
          </Typography>
          {status?.last_error && (
            <Alert severity="warning" sx={{ marginTop: 1 }}>
              {t('settings.backup.last-error', { message: status.last_error })}
            </Alert>
          )}
          <Button onClick={onBackupNow} disabled={isBusy || !status?.url}>
            {t('settings.backup.backup-now')}
          </Button>
        </Box>
      )}

      <Box sx={{ marginTop: 2 }}>
        <Typography variant="subtitle2">{t('settings.backup.restore-title')}</Typography>
        <Button onClick={onLoadBackups} disabled={isBusy || !canConnect}>
          {t('settings.backup.show-backups')}
        </Button>
        {backups && backups.length === 0 && (
          <Typography variant="body2" color="text.secondary">{t('settings.backup.no-backups')}</Typography>
        )}
        {backups && backups.length > 0 && (
          <Stack direction={{ xs: 'column', sm: 'row' }} spacing={1} sx={{ alignItems: 'center' }}>
            <TextField
              select
              fullWidth
              size="small"
              label={t('settings.backup.choose-backup')}
              value={selected}
              onChange={(event) => setSelected(event.target.value)}
            >
              {backups.map(backup => (
                <MenuItem key={backup.name} value={backup.name}>{backupLabel(backup)}</MenuItem>
              ))}
            </TextField>
            <Button variant="outlined" color="warning" disabled={isBusy || !selected}
              onClick={() => setConfirmOpen(true)}>
              {t('settings.backup.restore')}
            </Button>
          </Stack>
        )}
      </Box>

      <Dialog open={confirmOpen} onClose={() => setConfirmOpen(false)}>
        <DialogTitle>{t('settings.backup.confirm-title')}</DialogTitle>
        <DialogContent>
          <DialogContentText>{t('settings.backup.confirm-text')}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmOpen(false)}>{t('settings.backup.cancel')}</Button>
          <Button color="warning" onClick={onRestore}>{t('settings.backup.restore')}</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default BackupPanel;
