import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  FormControlLabel,
  MenuItem,
  Switch,
  TextField,
} from '@mui/material';

import request from '../../utils/request';

export const NO_READER = 'none';

// Requests reject with a plain string (RPC error message), not an Error object
const errorText = error => (typeof error === 'string' ? error : error?.message);

const fieldValue = (field, value) => (value === undefined ? field.default : value);

// Loads the reader state and applies a reader choice: enables the needed system
// interface, installs the reader software, then stores the config. Everything
// only takes effect after the Jukebox restarts (or a reboot for interfaces).
export const useReaderSettings = () => {
  const { t } = useTranslation();
  const [types, setTypes] = useState({});
  const [initial, setInitial] = useState({ module: NO_READER, config: {} });
  const [module, setModule] = useState(NO_READER);
  const [config, setConfig] = useState({});
  const [interfaces, setInterfaces] = useState({});
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const [{ result, error }, { result: ifaces }] = await Promise.all([
        request('getReaderSettings'),
        request('getInterfaceStatus'),
      ]);
      if (cancelled) return;
      if (error || !result || !Array.isArray(result.readers)) {
        setLoadError(errorText(error) || t('settings.rfid.error-load'));
      }
      else {
        const first = result.readers[0];
        setTypes(result.types);
        if (first && first.supported) {
          setInitial({ module: first.module, config: first.config });
          setModule(first.module);
          setConfig(first.config);
        }
      }
      setInterfaces(ifaces || {});
      setIsLoading(false);
    };
    load();
    return () => { cancelled = true; };
  }, [t]);

  const chooseModule = useCallback((next) => {
    setModule(next);
    setConfig({});
  }, []);

  const setField = useCallback((key, value) => {
    setConfig(previous => ({ ...previous, [key]: value }));
  }, []);

  const spec = types[module];
  const fullConfig = spec
    ? Object.fromEntries(spec.fields.map(field => [field.key, fieldValue(field, config[field.key])]))
    : {};

  const isDirty = module !== initial.module
    || (spec && spec.fields.some(field => (
      fieldValue(field, config[field.key]) !== fieldValue(field, initial.config[field.key])
    )));

  // Returns { error, rebootRequired }; throws nothing.
  const save = async () => {
    let rebootRequired = false;
    if (spec) {
      const needed = spec.interface;
      if (needed && interfaces[needed] && interfaces[needed].available && !interfaces[needed].enabled) {
        const { error } = await request('enableInterface', { name: needed });
        if (error) return { error: errorText(error) || t('settings.rfid.error-interface') };
        setInterfaces(previous => ({ ...previous, [needed]: { ...previous[needed], enabled: true } }));
        rebootRequired = true;
      }
      if (!spec.installed) {
        const { error } = await request('installReaderDependencies', { module });
        if (error) return { error: errorText(error) || t('settings.rfid.error-install') };
        setTypes(previous => ({ ...previous, [module]: { ...previous[module], installed: true } }));
      }
    }
    const { error } = await request('setReader', { module, config: fullConfig });
    if (error) return { error: errorText(error) || t('settings.rfid.error-save') };
    setInitial({ module, config: fullConfig });
    return { rebootRequired };
  };

  return {
    types, module, spec, config: fullConfig, interfaces, isLoading, loadError,
    isDirty, chooseModule, setField, save,
  };
};

export const ReaderFields = ({ settings, disabled = false }) => {
  const { t } = useTranslation();
  const { types, module, spec, config, interfaces, chooseModule, setField } = settings;
  const needed = spec && spec.interface;
  const interfaceOff = needed && interfaces[needed] && interfaces[needed].available
    && !interfaces[needed].enabled;

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <TextField
        select
        fullWidth
        disabled={disabled}
        label={t('settings.rfid.reader')}
        value={module}
        onChange={event => chooseModule(event.target.value)}
      >
        <MenuItem value={NO_READER}>{t('settings.rfid.none')}</MenuItem>
        {Object.entries(types).map(([name, type]) => (
          <MenuItem key={name} value={name}>{type.label}</MenuItem>
        ))}
      </TextField>

      {spec && spec.fields.map((field) => {
        const label = t(`settings.rfid.fields.${field.key}`);
        const hint = t(`settings.rfid.hints.${field.key}`, { defaultValue: '' });
        if (field.kind === 'bool') {
          return (
            <FormControlLabel
              key={field.key}
              control={(
                <Switch
                  disabled={disabled}
                  checked={config[field.key]}
                  onChange={event => setField(field.key, event.target.checked)}
                />
              )}
              label={label}
            />
          );
        }
        if (field.kind === 'choice') {
          return (
            <TextField
              select
              key={field.key}
              disabled={disabled}
              label={label}
              helperText={hint || undefined}
              value={config[field.key]}
              onChange={event => setField(field.key, event.target.value)}
            >
              {field.choices.map(choice => <MenuItem key={choice} value={choice}>{choice}</MenuItem>)}
            </TextField>
          );
        }
        const isInt = field.kind === 'int';
        const raw = config[field.key];
        const outOfRange = isInt && (!Number.isInteger(raw) || raw < field.min || raw > field.max);
        return (
          <TextField
            key={field.key}
            disabled={disabled}
            label={label}
            type={isInt ? 'number' : 'text'}
            error={outOfRange}
            helperText={outOfRange
              ? t('settings.rfid.range', { min: field.min, max: field.max })
              : hint || undefined}
            slotProps={isInt ? { htmlInput: { min: field.min, max: field.max } } : undefined}
            value={raw}
            onChange={event => setField(
              field.key,
              isInt ? (event.target.value === '' ? NaN : Number(event.target.value)) : event.target.value,
            )}
          />
        );
      })}

      {spec && spec.fields.length === 0 && (
        <Alert severity="info">{t('settings.rfid.no-options')}</Alert>
      )}
      {spec && !spec.installed && (
        <Alert severity="info">{t('settings.rfid.will-install')}</Alert>
      )}
      {interfaceOff && (
        <Alert severity="info">{t(`settings.rfid.will-enable-${needed}`)}</Alert>
      )}
    </Box>
  );
};

export const isConfigValid = (settings) => {
  const { spec, config } = settings;
  if (!spec) return true;
  return spec.fields.every((field) => {
    const value = config[field.key];
    if (field.kind === 'int') return Number.isInteger(value) && value >= field.min && value <= field.max;
    if (field.kind === 'str') return typeof value === 'string' && value.startsWith('/dev/');
    return true;
  });
};
