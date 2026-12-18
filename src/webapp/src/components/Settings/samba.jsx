import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Card,
  CardContent,
  CardHeader,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  FormGroup,
  IconButton,
  InputAdornment,
  TextField,
} from '@mui/material';
import VisibilityIcon from '@mui/icons-material/Visibility';
import VisibilityOffIcon from '@mui/icons-material/VisibilityOff';

import { SwitchWithLoader } from '../general';

import request from '../../utils/request';

const MIN_PASSWORD_LENGTH = 8;

const SettingsSamba = () => {
  const { t } = useTranslation();
  const [status, setStatus] = useState({ installed: false, enabled: false });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [username, setUsername] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showDialogPassword, setShowDialogPassword] = useState(false);

  const apply = async (enabled, newPassword = null, newUsername = null) => {
    setIsLoading(true);
    setError(null);
    const { result, error: requestError } = await request('setSamba', {
      enabled,
      password: newPassword,
      ...(newUsername ? { username: newUsername } : {}),
    });
    if (requestError) {
      setError(requestError.message || t('settings.samba.error'));
    }
    else {
      setStatus(result);
    }
    setIsLoading(false);
  };

  useEffect(() => {
    const load = async () => {
      const { result, error: requestError } = await request('getSambaStatus');
      if (requestError) setError(requestError.message || t('settings.samba.error'));
      else setStatus(result);
      setIsLoading(false);
    };
    load();
  }, [t]);

  const isTooShort = password.length > 0 && password.length < MIN_PASSWORD_LENGTH;

  const openDialog = () => {
    setUsername(status.username || '');
    setPassword(status.enabled && status.password ? status.password : '');
    setShowDialogPassword(false);
    setIsDialogOpen(true);
  };

  const closeDialog = () => {
    setIsDialogOpen(false);
    setPassword('');
  };

  const onToggle = () => {
    if (status.enabled) apply(false);
    else openDialog();
  };

  const onConfirm = async () => {
    const chosenPassword = password;
    const chosenUsername = username.trim();
    closeDialog();
    await apply(true, chosenPassword, chosenUsername);
  };

  const visibilityAdornment = (visible, toggle) => (
    <InputAdornment position="end">
      <IconButton
        edge="end"
        aria-label={t(visible ? 'settings.samba.hide-password' : 'settings.samba.show-password')}
        onClick={toggle}
      >
        {visible ? <VisibilityOffIcon /> : <VisibilityIcon />}
      </IconButton>
    </InputAdornment>
  );

  return (
    <Card>
      <CardHeader title={t('settings.samba.title')} />
      <Divider />
      <CardContent>
        {error && <Alert severity="error" sx={{ marginBottom: 1 }}>{error}</Alert>}
        <FormGroup>
          <FormControlLabel
            sx={{ justifyContent: 'space-between', marginLeft: '0' }}
            control={
              <SwitchWithLoader
                isLoading={isLoading}
                checked={status.enabled}
                disabled={!status.installed}
                onChange={onToggle}
              />
            }
            label={t('settings.samba.control-label')}
            labelPlacement="start"
          />
        </FormGroup>
        {status.enabled && (
          <>
            <TextField
              fullWidth
              margin="dense"
              size="small"
              label={t('settings.samba.username-label')}
              value={status.username || ''}
              slotProps={{ input: { readOnly: true } }}
            />
            <TextField
              fullWidth
              margin="dense"
              size="small"
              label={t('settings.samba.password-label')}
              type={showPassword ? 'text' : 'password'}
              value={status.password || ''}
              helperText={status.password ? undefined : t('settings.samba.password-unknown')}
              slotProps={{
                input: {
                  readOnly: true,
                  endAdornment: status.password
                    ? visibilityAdornment(showPassword, () => setShowPassword(!showPassword))
                    : null,
                },
              }}
            />
            <Button sx={{ marginTop: 1 }} onClick={openDialog} disabled={isLoading}>
              {t('settings.samba.change')}
            </Button>
          </>
        )}
      </CardContent>
      <Dialog open={isDialogOpen} onClose={() => setIsDialogOpen(false)}>
        <DialogTitle>{t('settings.samba.password-title')}</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            fullWidth
            margin="dense"
            autoComplete="off"
            label={t('settings.samba.username-label')}
            helperText={t('settings.samba.username-hint')}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
          />
          <TextField
            fullWidth
            margin="dense"
            type={showDialogPassword ? 'text' : 'password'}
            autoComplete="new-password"
            label={t('settings.samba.password-label')}
            error={isTooShort}
            helperText={t(isTooShort ? 'settings.samba.password-too-short' : 'settings.samba.password-hint',
              { count: MIN_PASSWORD_LENGTH })}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            slotProps={{
              input: {
                endAdornment: visibilityAdornment(
                  showDialogPassword,
                  () => setShowDialogPassword(!showDialogPassword),
                ),
              },
            }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={closeDialog}>
            {t('settings.samba.cancel')}
          </Button>
          <Button onClick={onConfirm} disabled={password.length < MIN_PASSWORD_LENGTH}>
            {t(status.enabled ? 'settings.samba.save' : 'settings.samba.enable')}
          </Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
};

export default SettingsSamba;
