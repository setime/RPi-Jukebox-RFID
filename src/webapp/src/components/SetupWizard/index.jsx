import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  FormControlLabel,
  MenuItem,
  Step,
  StepLabel,
  Stepper,
  Switch,
  TextField,
} from '@mui/material';

import request from '../../utils/request';
import BackupPanel from '../Backup';
import { HotspotFields, useHotspotSettings } from '../Hotspot';
import { ReaderFields, isConfigValid, useReaderSettings } from '../RfidReader';
import {
  MIN_SAMBA_PASSWORD_LENGTH,
  isValidHostname,
  isValidSambaPassword,
  normalizeHostname,
} from './validation';

const LANGUAGES = { en: 'English', de: 'Deutsch' };
const STEPS = ['welcome', 'name', 'sharing', 'hotspot', 'reader', 'finish'];

const SetupWizard = () => {
  const { t, i18n } = useTranslation();
  const [isOpen, setIsOpen] = useState(false);
  const [step, setStep] = useState(0);
  const [hostname, setHostname] = useState('');
  const [sambaEnabled, setSambaEnabled] = useState(false);
  const [sambaPassword, setSambaPassword] = useState('');
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState(null);
  const [needsReboot, setNeedsReboot] = useState(false);
  const [needsRestart, setNeedsRestart] = useState(false);
  const [isRestoreOpen, setIsRestoreOpen] = useState(false);
  const reader = useReaderSettings();
  const hotspot = useHotspotSettings();
  // An existing configuration is only touched after the user chose to review it.
  const [hasExisting, setHasExisting] = useState(false);
  const [isReviewing, setIsReviewing] = useState(false);
  const [initialHostname, setInitialHostname] = useState('');
  const [sambaWasEnabled, setSambaWasEnabled] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      const { result, error: stateError } = await request('getSetupState');
      // Stay hidden when the state is unknown, e.g. backend not ready yet.
      if (cancelled || stateError || !result || result.done !== false) return;
      const [{ result: name }, { result: samba }] = await Promise.all([
        request('getHostname'),
        request('getSambaStatus'),
      ]);
      if (cancelled) return;
      if (typeof name === 'string') {
        setHostname(name);
        setInitialHostname(name);
      }
      if (samba && samba.enabled) {
        setSambaEnabled(true);
        setSambaWasEnabled(true);
      }
      setHasExisting(result.existing === true);
      setIsOpen(true);
    };
    load();
    return () => { cancelled = true; };
  }, []);

  const currentLanguage = (i18n.resolvedLanguage || i18n.language || 'en').slice(0, 2);

  const finish = async () => {
    setIsBusy(true);
    const { error: finishError } = await request('completeSetup');
    setIsBusy(false);
    if (finishError) {
      setError(finishError.message || t('setup.error'));
      return;
    }
    setIsOpen(false);
  };

  const applyAndContinue = async () => {
    setError(null);
    const name = STEPS[step];

    if (name === 'name' && normalizeHostname(hostname) !== initialHostname) {
      setIsBusy(true);
      const { error: nameError } = await request('setHostname', {
        name: normalizeHostname(hostname),
      });
      setIsBusy(false);
      if (nameError) {
        setError(nameError.message || t('setup.error'));
        return;
      }
      setNeedsReboot(true);
    }

    const sambaChanged = sambaEnabled !== sambaWasEnabled
      || (sambaEnabled && sambaPassword !== '');
    if (name === 'sharing' && sambaChanged) {
      setIsBusy(true);
      const { error: sambaError } = await request('setSamba', {
        enabled: sambaEnabled,
        password: sambaEnabled ? sambaPassword || null : null,
      });
      setIsBusy(false);
      setSambaPassword('');
      if (sambaError) {
        setError(sambaError.message || t('setup.error'));
        return;
      }
    }

    if (name === 'hotspot' && hotspot.isDirty) {
      setIsBusy(true);
      const { error: hotspotError } = await hotspot.save();
      setIsBusy(false);
      if (hotspotError) {
        setError(hotspotError);
        return;
      }
    }

    if (name === 'reader' && reader.isDirty) {
      setIsBusy(true);
      const { error: readerError, rebootRequired } = await reader.save();
      setIsBusy(false);
      if (readerError) {
        setError(readerError);
        return;
      }
      if (rebootRequired) setNeedsReboot(true);
      else setNeedsRestart(true);
    }

    setStep(step + 1);
  };

  const canContinue = () => {
    if (isBusy) return false;
    if (STEPS[step] === 'name') return isValidHostname(hostname);
    if (STEPS[step] === 'hotspot') return !hotspot.isLoading && hotspot.isValid;
    if (STEPS[step] === 'reader') return !reader.isLoading && isConfigValid(reader);
    if (STEPS[step] === 'sharing' && sambaEnabled) {
      // A running share keeps its password unless a new one is typed.
      return sambaWasEnabled && sambaPassword === '' ? true : isValidSambaPassword(sambaPassword);
    }
    return true;
  };

  const reboot = async () => {
    setIsBusy(true);
    await request('completeSetup');
    await request(needsReboot ? 'reboot' : 'restartService');
  };

  const isLastStep = step === STEPS.length - 1;
  const showExistingQuestion = hasExisting && !isReviewing;

  return (
    <>
    <Dialog
      open={isOpen}
      fullWidth
      maxWidth="sm"
      aria-labelledby="setup-title"
      // Everything already runs in the background; dismissing the question
      // about an existing configuration simply keeps it.
      onClose={showExistingQuestion && !isBusy ? finish : undefined}
    >
      <DialogTitle id="setup-title">{t('setup.title')}</DialogTitle>
      <DialogContent>
        {showExistingQuestion && (
          <DialogContentText>{t('setup.existing.text')}</DialogContentText>
        )}
        {!showExistingQuestion && (
          <Stepper activeStep={step} alternativeLabel sx={{ marginBottom: 3 }}>
            {STEPS.map(name => (
              <Step key={name}><StepLabel>{t(`setup.steps.${name}`)}</StepLabel></Step>
            ))}
          </Stepper>
        )}
        {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}

        {!showExistingQuestion && STEPS[step] === 'welcome' && (
          <Box>
            <DialogContentText sx={{ marginBottom: 2 }}>{t('setup.welcome.text')}</DialogContentText>
            <TextField
              select
              fullWidth
              label={t('setup.welcome.language')}
              value={LANGUAGES[currentLanguage] ? currentLanguage : 'en'}
              onChange={event => i18n.changeLanguage(event.target.value)}
            >
              {Object.entries(LANGUAGES).map(([code, label]) => (
                <MenuItem key={code} value={code}>{label}</MenuItem>
              ))}
            </TextField>
            <Button sx={{ marginTop: 2 }} onClick={() => setIsRestoreOpen(true)}>
              {t('setup.welcome.restore')}
            </Button>
          </Box>
        )}

        {!showExistingQuestion && STEPS[step] === 'name' && (
          <TextField
            autoFocus
            fullWidth
            label={t('setup.name.label')}
            helperText={t('setup.name.hint')}
            error={hostname !== '' && !isValidHostname(hostname)}
            value={hostname}
            onChange={event => setHostname(event.target.value)}
          />
        )}

        {!showExistingQuestion && STEPS[step] === 'sharing' && (
          <Box>
            <DialogContentText sx={{ marginBottom: 1 }}>{t('setup.sharing.text')}</DialogContentText>
            <FormControlLabel
              control={
                <Switch checked={sambaEnabled} onChange={event => setSambaEnabled(event.target.checked)} />
              }
              label={t('setup.sharing.label')}
            />
            {sambaEnabled && (
              <TextField
                fullWidth
                margin="dense"
                type="password"
                autoComplete="new-password"
                label={t('settings.samba.password-label')}
                helperText={sambaWasEnabled
                  ? t('setup.sharing.keep-password')
                  : t('settings.samba.password-hint', { count: MIN_SAMBA_PASSWORD_LENGTH })}
                value={sambaPassword}
                onChange={event => setSambaPassword(event.target.value)}
              />
            )}
          </Box>
        )}

        {!showExistingQuestion && STEPS[step] === 'hotspot' && (
          <Box>
            <DialogContentText sx={{ marginBottom: 2 }}>{t('setup.hotspot.text')}</DialogContentText>
            {hotspot.loadError
              ? <Alert severity="error">{hotspot.loadError}</Alert>
              : <HotspotFields settings={hotspot} disabled={isBusy} />}
          </Box>
        )}

        {!showExistingQuestion && STEPS[step] === 'reader' && (
          <Box>
            <DialogContentText sx={{ marginBottom: 2 }}>{t('setup.reader.text')}</DialogContentText>
            {reader.loadError
              ? <Alert severity="error">{reader.loadError}</Alert>
              : <ReaderFields settings={reader} disabled={isBusy} />}
          </Box>
        )}

        {!showExistingQuestion && STEPS[step] === 'finish' && (
          <DialogContentText>
            {needsReboot && t('setup.finish.reboot')}
            {!needsReboot && needsRestart && t('setup.finish.restart-service')}
            {!needsReboot && !needsRestart && t('setup.finish.done')}
          </DialogContentText>
        )}
      </DialogContent>
      <DialogActions>
        {showExistingQuestion && (
          <>
            <Button onClick={finish} disabled={isBusy}>{t('setup.existing.keep')}</Button>
            <Button variant="contained" onClick={() => setIsReviewing(true)} disabled={isBusy}>
              {t('setup.existing.review')}
            </Button>
          </>
        )}
        {showExistingQuestion ? null : step === 0 && (
          <Button onClick={finish} disabled={isBusy}>{t('setup.skip')}</Button>
        )}
        {!showExistingQuestion && step > 0 && !isLastStep && (
          <Button onClick={() => setStep(step - 1)} disabled={isBusy}>{t('setup.back')}</Button>
        )}
        {!showExistingQuestion && !isLastStep && (
          <Button variant="contained" onClick={applyAndContinue} disabled={!canContinue()}>
            {t('setup.next')}
          </Button>
        )}
        {!showExistingQuestion && isLastStep && !needsReboot && !needsRestart && (
          <Button variant="contained" onClick={finish} disabled={isBusy}>{t('setup.finish.close')}</Button>
        )}
        {!showExistingQuestion && isLastStep && (needsReboot || needsRestart) && (
          <>
            <Button onClick={finish} disabled={isBusy}>{t('setup.finish.later')}</Button>
            <Button variant="contained" onClick={reboot} disabled={isBusy}>{t('setup.finish.restart')}</Button>
          </>
        )}
      </DialogActions>
    </Dialog>
    <Dialog open={isRestoreOpen} fullWidth maxWidth="sm" onClose={() => setIsRestoreOpen(false)}>
      <DialogTitle>{t('setup.welcome.restore')}</DialogTitle>
      <DialogContent>
        <BackupPanel showSchedule={false} />
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setIsRestoreOpen(false)}>{t('setup.back')}</Button>
      </DialogActions>
    </Dialog>
    </>
  );
};

export default SetupWizard;
