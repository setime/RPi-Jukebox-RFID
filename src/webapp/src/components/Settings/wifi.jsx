import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Autocomplete,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  Chip,
  CircularProgress,
  Divider,
  FormControlLabel,
  IconButton,
  InputAdornment,
  List,
  ListItem,
  ListItemText,
  Checkbox,
  TextField,
  Typography,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import LockIcon from '@mui/icons-material/Lock';
import VisibilityIcon from '@mui/icons-material/Visibility';
import VisibilityOffIcon from '@mui/icons-material/VisibilityOff';
import WifiIcon from '@mui/icons-material/Wifi';

import request from '../../utils/request';

export const MIN_PASSWORD_LENGTH = 8;
export const MAX_PASSWORD_LENGTH = 63;
const MAX_SSID_BYTES = 32;

const emptyForm = { ssid: '', password: '', hidden: false };

export const isSsidValid = (ssid) => (
  ssid.length > 0
  && new TextEncoder().encode(ssid).length <= MAX_SSID_BYTES
  // eslint-disable-next-line no-control-regex
  && !/[\u0000-\u001f\u007f]/.test(ssid)
);

// An empty password means an open network
export const isPasswordValid = (password) => (
  password === ''
  || (password.length >= MIN_PASSWORD_LENGTH
    && password.length <= MAX_PASSWORD_LENGTH
    && /^[\x20-\x7e]+$/.test(password))
);

const errorText = (error, fallback) => (error && error.message) || fallback;

const SettingsWifi = () => {
  const { t } = useTranslation();
  const [networks, setNetworks] = useState([]);
  const [visible, setVisible] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState(null);

  const load = useCallback(async () => {
    setIsLoading(true);
    const { result, error: loadError } = await request('getWifiNetworks');
    if (loadError) setError(errorText(loadError, t('settings.wifi.error')));
    else setNetworks(result || []);
    setIsLoading(false);
  }, [t]);

  useEffect(() => { load(); }, [load]);

  const scan = async () => {
    setIsScanning(true);
    setError(null);
    const { result, error: scanError } = await request('scanWifiNetworks');
    if (scanError) setError(errorText(scanError, t('settings.wifi.scan-failed')));
    else setVisible(result || []);
    setIsScanning(false);
  };

  // Run a change, then show the resulting list or the failure
  const change = async (command, args, successText) => {
    setIsBusy(true);
    setError(null);
    setMessage(null);
    const { result, error: changeError } = await request(command, args);
    if (changeError) {
      setError(errorText(changeError, t('settings.wifi.error')));
    } else {
      if (Array.isArray(result)) setNetworks(result);
      setMessage(successText);
    }
    setIsBusy(false);
    return !changeError;
  };

  const add = async () => {
    const ssid = form.ssid;
    const saved = await change(
      'addWifiNetwork',
      { ssid, password: form.password, hidden: form.hidden },
      t('settings.wifi.saved', { ssid }),
    );
    if (saved) setForm(emptyForm);
  };

  const known = networks.some(network => network.ssid === form.ssid);
  const canAdd = !isBusy && isSsidValid(form.ssid) && isPasswordValid(form.password);

  return (
    <Card>
      <CardHeader title={t('settings.wifi.title')} />
      <Divider />
      <CardContent>
        <Typography variant="body2" color="text.secondary" sx={{ marginBottom: 2 }}>
          {t('settings.wifi.description')}
        </Typography>
        {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
        {message && <Alert severity="success" sx={{ marginBottom: 2 }}>{message}</Alert>}

        {isLoading && <CircularProgress size={24} />}
        {!isLoading && networks.length === 0 && (
          <Typography variant="body2" sx={{ marginBottom: 2 }}>{t('settings.wifi.none')}</Typography>
        )}
        <List dense disablePadding>
          {networks.map(network => (
            <ListItem
              key={network.uuid}
              disableGutters
              secondaryAction={(
                <>
                  {!network.active && (
                    <Button
                      size="small"
                      disabled={isBusy}
                      onClick={() => change(
                        'connectWifiNetwork', { uuid: network.uuid },
                        t('settings.wifi.connecting', { ssid: network.ssid }),
                      )}
                    >
                      {t('settings.wifi.connect')}
                    </Button>
                  )}
                  <IconButton
                    edge="end"
                    disabled={isBusy}
                    aria-label={t('settings.wifi.remove', { ssid: network.ssid })}
                    onClick={() => change(
                      'removeWifiNetwork', { uuid: network.uuid },
                      t('settings.wifi.removed', { ssid: network.ssid }),
                    )}
                  >
                    <DeleteIcon />
                  </IconButton>
                </>
              )}
            >
              <ListItemText
                primary={(
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                    <span>{network.ssid}</span>
                    {network.secured && <LockIcon fontSize="inherit" color="disabled" />}
                    {network.active && (
                      <Chip size="small" color="success" label={t('settings.wifi.connected')} />
                    )}
                    {network.hidden && (
                      <Chip size="small" variant="outlined" label={t('settings.wifi.hidden-chip')} />
                    )}
                  </Box>
                )}
              />
            </ListItem>
          ))}
        </List>

        <Typography variant="subtitle2" sx={{ marginTop: 2, marginBottom: 1 }}>
          {t('settings.wifi.add-title')}
        </Typography>
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <Autocomplete
            freeSolo
            options={visible}
            // Offer networks in range, but accept any typed name (hidden networks)
            getOptionLabel={option => (typeof option === 'string' ? option : option.ssid)}
            inputValue={form.ssid}
            onInputChange={(_, value) => setForm(current => ({ ...current, ssid: value }))}
            onChange={(_, value) => {
              if (value && typeof value !== 'string') {
                setForm(current => ({ ...current, ssid: value.ssid, password: value.secured ? current.password : '' }));
              }
            }}
            renderOption={(props, option) => (
              <li {...props} key={option.ssid}>
                <WifiIcon fontSize="small" sx={{ marginRight: 1 }} />
                {option.ssid}
                {option.secured && <LockIcon fontSize="inherit" sx={{ marginLeft: 1 }} />}
                <Typography variant="caption" color="text.secondary" sx={{ marginLeft: 'auto', paddingLeft: 2 }}>
                  {option.signal}%
                </Typography>
              </li>
            )}
            renderInput={params => (
              <TextField
                {...params}
                size="small"
                label={t('settings.wifi.ssid')}
                helperText={form.ssid && !isSsidValid(form.ssid)
                  ? t('settings.wifi.ssid-invalid')
                  : known && t('settings.wifi.update-hint')}
                error={form.ssid !== '' && !isSsidValid(form.ssid)}
              />
            )}
          />
          <TextField
            size="small"
            label={t('settings.wifi.password')}
            type={showPassword ? 'text' : 'password'}
            value={form.password}
            autoComplete="new-password"
            onChange={event => setForm({ ...form, password: event.target.value })}
            error={!isPasswordValid(form.password)}
            helperText={!isPasswordValid(form.password)
              ? t('settings.wifi.password-invalid', { min: MIN_PASSWORD_LENGTH, max: MAX_PASSWORD_LENGTH })
              : t('settings.wifi.password-hint')}
            slotProps={{
              input: {
                endAdornment: (
                  <InputAdornment position="end">
                    <IconButton
                      edge="end"
                      aria-label={t('settings.wifi.toggle-password')}
                      onClick={() => setShowPassword(!showPassword)}
                    >
                      {showPassword ? <VisibilityOffIcon /> : <VisibilityIcon />}
                    </IconButton>
                  </InputAdornment>
                ),
              },
            }}
          />
          <FormControlLabel
            control={(
              <Checkbox
                checked={form.hidden}
                onChange={event => setForm({ ...form, hidden: event.target.checked })}
              />
            )}
            label={t('settings.wifi.hidden')}
          />
          <Box sx={{ display: 'flex', gap: 1, justifyContent: 'flex-end' }}>
            <Button onClick={scan} disabled={isScanning || isBusy}>
              {isScanning ? t('settings.wifi.scanning') : t('settings.wifi.scan')}
            </Button>
            <Button variant="contained" onClick={add} disabled={!canAdd}>
              {known ? t('settings.wifi.update') : t('settings.wifi.add')}
            </Button>
          </Box>
        </Box>
      </CardContent>
    </Card>
  );
};

export default SettingsWifi;
