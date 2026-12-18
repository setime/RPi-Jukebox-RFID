import { useTranslation } from 'react-i18next';

import { Card, CardContent, CardHeader, Divider } from '@mui/material';

import BackupPanel from '../Backup';

const SettingsBackup = () => {
  const { t } = useTranslation();
  return (
    <Card>
      <CardHeader title={t('settings.backup.title')} />
      <Divider />
      <CardContent>
        <BackupPanel />
      </CardContent>
    </Card>
  );
};

export default SettingsBackup;
