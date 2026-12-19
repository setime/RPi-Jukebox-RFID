import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Card,
  CardActions,
  CardContent,
  CardHeader,
  Chip,
  CircularProgress,
  Divider,
  IconButton,
  MenuItem,
  TextField,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import DeleteIcon from '@mui/icons-material/Delete';

import request from '../../utils/request';

// GPIO (BCM) number -> physical pin on the 40-pin header, shown next to the GPIO number
const HEADER_PIN = {
  2: 3, 3: 5, 4: 7, 5: 29, 6: 31, 7: 26, 8: 24, 9: 21, 10: 19, 11: 23, 12: 32, 13: 33, 14: 8,
  15: 10, 16: 36, 17: 11, 18: 12, 19: 35, 20: 38, 21: 40, 22: 15, 23: 16, 24: 18, 25: 22, 26: 37, 27: 13,
};
const PINS = Object.keys(HEADER_PIN).map(Number);

// Requests reject with a plain string (RPC error message), not an Error object
const errorText = error => (typeof error === 'string' ? error : error?.message);

let nextKey = 0;
const withKey = row => ({ ...row, key: nextKey++ });

const sameRows = (a, b) => a.length === b.length
  && a.every((row, index) => row.function === b[index].function && row.pin === b[index].pin);

const POLL_WINDOW_SECONDS = 0.2;

const SettingsButtons = () => {
  const { t } = useTranslation();
  const [config, setConfig] = useState(null);
  const [rows, setRows] = useState([]);
  const [saved, setSaved] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState(null);
  const [isSaved, setIsSaved] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [testState, setTestState] = useState({ now: {}, seen: {} });
  const [testError, setTestError] = useState(null);
  const testing = useRef(false);

  const adopt = useCallback((next) => {
    setConfig(next);
    const editable = next.buttons
      .filter(button => button.editable)
      .map(({ function: fn, pin }) => ({ function: fn, pin }));
    setSaved(editable);
    setRows(editable.map(withKey));
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const { result, error: loadError } = await request('getButtonConfig');
      if (cancelled) return;
      if (loadError || !result || !Array.isArray(result.buttons)) {
        setError(errorText(loadError) || t('settings.buttons.error-load'));
      }
      else {
        adopt(result);
      }
      setIsLoading(false);
    };
    load();
    return () => { cancelled = true; };
  }, [adopt, t]);

  // Reads the buttons over and over while the test runs; each call watches for a moment,
  // so even a short tap is caught.
  useEffect(() => {
    if (!isTesting) return undefined;
    testing.current = true;
    const poll = async () => {
      while (testing.current) {
        const { result, error: pollError } = await request('getButtonStates', { window: POLL_WINDOW_SECONDS });
        if (!testing.current) return;
        if (pollError || !result) {
          setTestError(errorText(pollError) || t('settings.buttons.error-test'));
          setIsTesting(false);
          return;
        }
        setTestState((previous) => {
          const now = {};
          const seen = { ...previous.seen };
          result.buttons.forEach(({ pin, pressed }) => {
            now[pin] = pressed;
            if (pressed) seen[pin] = true;
          });
          return { now, seen };
        });
      }
    };
    poll();
    return () => { testing.current = false; };
  }, [isTesting, t]);

  const blocked = config?.blocked || {};
  const used = rows.map(row => row.pin);
  const pinProblem = (row) => {
    if (blocked[row.pin]) return t('settings.buttons.pin-blocked', { who: blocked[row.pin] });
    if (used.filter(pin => pin === row.pin).length > 1) return t('settings.buttons.pin-twice');
    return null;
  };
  const isValid = rows.every(row => !pinProblem(row));
  const isDirty = !sameRows(rows, saved);
  const canTest = config?.running && !isDirty && saved.length > 0;

  const update = (key, change) => {
    setIsSaved(false);
    setRows(previous => previous.map(row => (row.key === key ? { ...row, ...change } : row)));
  };

  const add = () => {
    setIsSaved(false);
    const free = PINS.find(pin => !blocked[pin] && !used.includes(pin));
    setRows(previous => [...previous, withKey({ function: config.functions[0], pin: free ?? PINS[0] })]);
  };

  const remove = (key) => {
    setIsSaved(false);
    setRows(previous => previous.filter(row => row.key !== key));
  };

  const apply = async () => {
    setIsBusy(true);
    setError(null);
    setIsTesting(false);
    const { error: saveError } = await request('setButtonConfig', {
      buttons_config: rows.map(({ function: fn, pin }) => ({ function: fn, pin })),
    });
    if (saveError) {
      setError(errorText(saveError) || t('settings.buttons.error-save'));
    }
    else {
      setSaved(rows.map(({ function: fn, pin }) => ({ function: fn, pin })));
      setIsSaved(true);
      setConfig(previous => ({ ...previous, running: false }));
    }
    setIsBusy(false);
  };

  const restart = async () => {
    setIsBusy(true);
    await request('restartService');
  };

  const toggleTest = () => {
    setTestError(null);
    setTestState({ now: {}, seen: {} });
    setIsTesting(previous => !previous);
  };

  const readOnly = config ? config.buttons.filter(button => !button.editable) : [];
  const testedCount = saved.filter(row => testState.seen[row.pin]).length;

  return (
    <Card>
      <CardHeader title={t('settings.buttons.title')} />
      <Divider />
      <CardContent>
        <Typography variant="body2" color="text.secondary" sx={{ marginBottom: 2 }}>
          {t('settings.buttons.description')}
        </Typography>
        {isLoading && <CircularProgress size={24} />}
        {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
        {isSaved && (
          <Alert severity="success" sx={{ marginBottom: 2 }}>{t('settings.buttons.saved')}</Alert>
        )}
        {testError && <Alert severity="error" sx={{ marginBottom: 2 }}>{testError}</Alert>}
        {config && (
          <>
            {rows.length === 0 && (
              <Typography sx={{ marginBottom: 2 }}>{t('settings.buttons.none')}</Typography>
            )}
            {rows.map((row) => {
              const problem = pinProblem(row);
              const isSavedRow = saved.some(item => item.pin === row.pin && item.function === row.function);
              const pressedNow = isTesting && isSavedRow && testState.now[row.pin];
              const wasPressed = isTesting && isSavedRow && testState.seen[row.pin];
              return (
                <Box
                  key={row.key}
                  data-testid="button-row"
                  sx={{ display: 'flex', gap: 1, alignItems: 'flex-start', flexWrap: 'wrap', marginBottom: 2 }}
                >
                  <TextField
                    select
                    size="small"
                    sx={{ flex: '2 1 160px' }}
                    label={t('settings.buttons.function')}
                    value={row.function}
                    disabled={isBusy}
                    onChange={event => update(row.key, { function: event.target.value })}
                  >
                    {config.functions.map(id => (
                      <MenuItem key={id} value={id}>{t(`settings.buttons.functions.${id}`)}</MenuItem>
                    ))}
                  </TextField>
                  <TextField
                    select
                    size="small"
                    sx={{ flex: '1 1 130px' }}
                    label={t('settings.buttons.pin')}
                    value={row.pin}
                    disabled={isBusy}
                    error={Boolean(problem)}
                    helperText={problem}
                    onChange={event => update(row.key, { pin: Number(event.target.value) })}
                  >
                    {PINS.map(pin => (
                      <MenuItem key={pin} value={pin} disabled={Boolean(blocked[pin])}>
                        {t('settings.buttons.pin-option', { gpio: pin, header: HEADER_PIN[pin] })}
                      </MenuItem>
                    ))}
                  </TextField>
                  {isTesting && isSavedRow && (
                    <Chip
                      sx={{ marginTop: '3px' }}
                      color={pressedNow ? 'success' : 'default'}
                      variant={pressedNow || wasPressed ? 'filled' : 'outlined'}
                      icon={wasPressed ? <CheckCircleIcon /> : undefined}
                      label={pressedNow
                        ? t('settings.buttons.pressed')
                        : wasPressed ? t('settings.buttons.works') : t('settings.buttons.waiting')}
                    />
                  )}
                  <IconButton
                    aria-label={t('settings.buttons.remove')}
                    disabled={isBusy}
                    onClick={() => remove(row.key)}
                  >
                    <DeleteIcon />
                  </IconButton>
                </Box>
              );
            })}
            <Button startIcon={<AddIcon />} onClick={add} disabled={isBusy}>
              {t('settings.buttons.add')}
            </Button>
            {readOnly.length > 0 && (
              <Box sx={{ marginTop: 2 }}>
                <Typography variant="subtitle2">{t('settings.buttons.custom-title')}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {t('settings.buttons.custom-text', { names: readOnly.map(button => button.name).join(', ') })}
                </Typography>
              </Box>
            )}
            {isTesting && (
              <Alert severity="info" sx={{ marginTop: 2 }}>
                {t('settings.buttons.testing', { done: testedCount, total: saved.length })}
              </Alert>
            )}
            {!isTesting && saved.length > 0 && !canTest && (
              <Typography variant="body2" color="text.secondary" sx={{ marginTop: 2 }}>
                {isDirty ? t('settings.buttons.test-save-first') : t('settings.buttons.test-restart-first')}
              </Typography>
            )}
          </>
        )}
      </CardContent>
      {config && (
        <CardActions sx={{ justifyContent: 'flex-end' }}>
          {isSaved && (
            <Button onClick={restart} disabled={isBusy}>{t('settings.buttons.restart-now')}</Button>
          )}
          <Button onClick={toggleTest} disabled={isBusy || !canTest}>
            {isTesting ? t('settings.buttons.stop-test') : t('settings.buttons.test')}
          </Button>
          <Button variant="contained" onClick={apply} disabled={isBusy || !isDirty || !isValid}>
            {isBusy ? t('settings.buttons.applying') : t('settings.buttons.apply')}
          </Button>
        </CardActions>
      )}
    </Card>
  );
};

export default SettingsButtons;
