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
  TextField,
} from '@mui/material';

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

  const apply = async (enabled, newPassword = null) => {
    setIsLoading(true);
    setError(null);
    const { result, error: requestError } = await request('setSamba', {
      enabled,
      password: newPassword,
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

  const onToggle = () => {
    if (status.enabled) apply(false);
    else setIsDialogOpen(true);
  };

  const onConfirm = async () => {
    setIsDialogOpen(false);
    const chosen = password;
    setPassword('');
    await apply(true, chosen);
  };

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
      </CardContent>
      <Dialog open={isDialogOpen} onClose={() => setIsDialogOpen(false)}>
        <DialogTitle>{t('settings.samba.password-title')}</DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            fullWidth
            margin="dense"
            type="password"
            autoComplete="new-password"
            label={t('settings.samba.password-label')}
            helperText={t('settings.samba.password-hint', { count: MIN_PASSWORD_LENGTH })}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => { setIsDialogOpen(false); setPassword(''); }}>
            {t('settings.samba.cancel')}
          </Button>
          <Button onClick={onConfirm} disabled={password.length < MIN_PASSWORD_LENGTH}>
            {t('settings.samba.enable')}
          </Button>
        </DialogActions>
      </Dialog>
    </Card>
  );
};

export default SettingsSamba;
