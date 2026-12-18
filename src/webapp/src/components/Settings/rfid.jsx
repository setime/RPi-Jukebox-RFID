import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Button,
  Card,
  CardActions,
  CardContent,
  CardHeader,
  CircularProgress,
  Divider,
} from '@mui/material';

import request from '../../utils/request';
import { ReaderFields, isConfigValid, useReaderSettings } from '../RfidReader';

const SettingsRfid = () => {
  const { t } = useTranslation();
  const settings = useReaderSettings();
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(null);

  const apply = async () => {
    setIsBusy(true);
    setError(null);
    const { error: saveError, rebootRequired } = await settings.save();
    setIsBusy(false);
    if (saveError) setError(saveError);
    else setSaved({ rebootRequired });
  };

  const restart = async () => {
    setIsBusy(true);
    await request(saved.rebootRequired ? 'reboot' : 'restartService');
  };

  return (
    <Card>
      <CardHeader title={t('settings.rfid.title')} />
      <Divider />
      <CardContent>
        {settings.isLoading && <CircularProgress size={24} />}
        {settings.loadError && <Alert severity="error">{settings.loadError}</Alert>}
        {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
        {saved && (
          <Alert severity="success" sx={{ marginBottom: 2 }}>
            {saved.rebootRequired ? t('settings.rfid.saved-reboot') : t('settings.rfid.saved-restart')}
          </Alert>
        )}
        {!settings.isLoading && !settings.loadError && (
          <ReaderFields
            settings={{ ...settings }}
            disabled={isBusy}
          />
        )}
      </CardContent>
      <CardActions sx={{ justifyContent: 'flex-end' }}>
        {saved && (
          <Button onClick={restart} disabled={isBusy}>
            {saved.rebootRequired ? t('settings.rfid.reboot-now') : t('settings.rfid.restart-now')}
          </Button>
        )}
        <Button
          variant="contained"
          onClick={apply}
          disabled={isBusy || settings.isLoading || !settings.isDirty || !isConfigValid(settings)}
        >
          {isBusy ? t('settings.rfid.applying') : t('settings.rfid.apply')}
        </Button>
      </CardActions>
    </Card>
  );
};

export default SettingsRfid;
