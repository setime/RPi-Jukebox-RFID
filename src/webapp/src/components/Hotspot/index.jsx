import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  FormControlLabel,
  Switch,
  TextField,
  Typography,
} from '@mui/material';

import request from '../../utils/request';
import {
  MAX_HOTSPOT_PASSWORD_LENGTH,
  MIN_HOTSPOT_PASSWORD_LENGTH,
  isValidHotspotPassword,
  isValidHotspotSsid,
} from '../SetupWizard/validation';

export const DEFAULT_SSID = 'Phoniebox';

// Requests reject with a plain string (RPC error message), not an Error object
const errorText = error => (typeof error === 'string' ? error : error?.message);

// Loads the hotspot state and applies changes. The hotspot is a fallback that
// only starts when no known Wi-Fi network is in range, so saving never cuts the
// current connection. The password cannot be read back; it is only sent when
// the hotspot is enabled or its network name changes.
export const useHotspotSettings = () => {
  const { t } = useTranslation();
  // Keep the load effect independent of the translation function's identity
  const tRef = useRef(t);
  tRef.current = t;
  const [status, setStatus] = useState({
    available: true, enabled: false, active: false, ssid: '', ip: '',
  });
  const [enabled, setEnabled] = useState(false);
  const [ssid, setSsid] = useState(DEFAULT_SSID);
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);

  const adopt = useCallback((next) => {
    setStatus(next);
    setEnabled(next.enabled);
    setSsid(next.ssid || DEFAULT_SSID);
    setPassword('');
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const { result, error } = await request('getHotspotStatus');
      if (cancelled) return;
      if (error || !result || typeof result.available !== 'boolean') {
        setLoadError(errorText(error) || tRef.current('settings.autohotspot.error-load'));
      }
      else {
        adopt(result);
      }
      setIsLoading(false);
    };
    load();
    return () => { cancelled = true; };
  }, [adopt]);

  // A running hotspot keeps its password unless a new one is typed.
  const keepsPassword = status.enabled && ssid === status.ssid && password === '';
  const isDirty = enabled !== status.enabled
    || (enabled && (ssid !== status.ssid || password !== ''));
  const isValid = !enabled || (
    isValidHotspotSsid(ssid) && (keepsPassword || isValidHotspotPassword(password))
  );

  // Returns { error }; throws nothing.
  const save = async () => {
    const { result, error } = await request('setHotspot', {
      enabled,
      ssid: enabled ? ssid : null,
      password: enabled ? password : null,
    });
    if (error) return { error: errorText(error) || t('settings.autohotspot.error-save') };
    adopt(result);
    return {};
  };

  return {
    status, enabled, setEnabled, ssid, setSsid, password, setPassword,
    keepsPassword, isLoading, loadError, isDirty, isValid, save,
  };
};

export const HotspotFields = ({ settings, disabled = false }) => {
  const { t } = useTranslation();
  const {
    status, enabled, setEnabled, ssid, setSsid, password, setPassword, keepsPassword,
  } = settings;

  if (!status.available) {
    return <Alert severity="info">{t('settings.autohotspot.unavailable')}</Alert>;
  }

  return (
    <Box>
      <FormControlLabel
        sx={{ justifyContent: 'space-between', marginLeft: 0, width: '100%' }}
        control={
          <Switch
            checked={enabled}
            disabled={disabled}
            onChange={event => setEnabled(event.target.checked)}
          />
        }
        label={t('settings.autohotspot.control-label')}
        labelPlacement="start"
      />
      {enabled && (
        <>
          <TextField
            fullWidth
            margin="dense"
            label={t('settings.autohotspot.ssid')}
            disabled={disabled}
            error={ssid !== '' && !isValidHotspotSsid(ssid)}
            helperText={t('settings.autohotspot.ssid-hint')}
            value={ssid}
            onChange={event => setSsid(event.target.value)}
          />
          <TextField
            fullWidth
            margin="dense"
            type="password"
            autoComplete="new-password"
            label={t('settings.autohotspot.password')}
            disabled={disabled}
            error={password !== '' && !isValidHotspotPassword(password)}
            helperText={keepsPassword
              ? t('settings.autohotspot.keep-password')
              : t('settings.autohotspot.password-hint', {
                min: MIN_HOTSPOT_PASSWORD_LENGTH, max: MAX_HOTSPOT_PASSWORD_LENGTH,
              })}
            value={password}
            onChange={event => setPassword(event.target.value)}
          />
          <Typography variant="body2" color="text.secondary" sx={{ marginTop: 1 }}>
            {t('settings.autohotspot.ip', { ip: status.ip })}
          </Typography>
        </>
      )}
      {status.active && (
        <Alert severity="success" sx={{ marginTop: 1 }}>{t('settings.autohotspot.active')}</Alert>
      )}
    </Box>
  );
};
