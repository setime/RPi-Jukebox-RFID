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
  Typography,
} from '@mui/material';

import { HotspotFields, useHotspotSettings } from '../Hotspot';

const SettingsAutoHotspot = () => {
  const { t } = useTranslation();
  const settings = useHotspotSettings();
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);

  const apply = async () => {
    setIsBusy(true);
    setError(null);
    setSaved(false);
    const { error: saveError } = await settings.save();
    setIsBusy(false);
    if (saveError) setError(saveError);
    else setSaved(true);
  };

  return (
    <Card>
      <CardHeader title={t('settings.autohotspot.title')} />
      <Divider />
      <CardContent>
        <Typography variant="body2" color="text.secondary" sx={{ marginBottom: 2 }}>
          {t('settings.autohotspot.description')}
        </Typography>
        {settings.isLoading && <CircularProgress size={24} />}
        {settings.loadError && <Alert severity="error">{settings.loadError}</Alert>}
        {error && <Alert severity="error" sx={{ marginBottom: 2 }}>{error}</Alert>}
        {saved && (
          <Alert severity="success" sx={{ marginBottom: 2 }}>
            {t('settings.autohotspot.saved')}
          </Alert>
        )}
        {!settings.isLoading && !settings.loadError && (
          <HotspotFields settings={settings} disabled={isBusy} />
        )}
      </CardContent>
      {settings.status.available && !settings.loadError && (
        <CardActions sx={{ justifyContent: 'flex-end' }}>
          <Button
            variant="contained"
            onClick={apply}
            disabled={isBusy || settings.isLoading || !settings.isDirty || !settings.isValid}
          >
            {isBusy ? t('settings.autohotspot.applying') : t('settings.autohotspot.apply')}
          </Button>
        </CardActions>
      )}
    </Card>
  );
};

export default SettingsAutoHotspot;
