import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router-dom';

import { Box, Grid, Tab, Tabs } from '@mui/material';

import SettingsAudio from './audio/index';
import SettingsAutoHotspot from './autohotspot';
import SettingsBackup from './backup';
import SettingsButtons from './buttons';
import SettingsGeneral from './general';
import SettingsNetwork from './network';
import SettingsRfid from './rfid';
import SettingsSamba from './samba';
import SettingsSecondSwipe from './secondswipe';
import SettingsSpotify from './spotify';
import SettingsStatus from './status/index';
import SettingsTimers from './timers/index';
import SystemControls from './systemcontrols';
import SettingsWifi from './wifi';

export const GROUPS = [
  { id: 'playback', cards: [SettingsGeneral, SettingsAudio, SettingsTimers, SettingsSpotify] },
  { id: 'cards', cards: [SettingsRfid, SettingsSecondSwipe] },
  { id: 'network', cards: [SettingsNetwork, SettingsWifi, SettingsAutoHotspot, SettingsSamba] },
  { id: 'system', cards: [SettingsButtons, SettingsBackup, SystemControls] },
];

const Settings = () => {
  const { t } = useTranslation();
  // The tab lives in the route (#/settings?tab=network), not in a bare hash: the app uses
  // hash routing, so a plain "#network" would replace the route and break a reload.
  const [searchParams, setSearchParams] = useSearchParams();
  const requested = searchParams.get('tab');
  const active = GROUPS.some(({ id }) => id === requested) ? requested : GROUPS[0].id;

  const select = (id) => setSearchParams({ tab: id }, { replace: true });

  const group = GROUPS.find(({ id }) => id === active);

  return (
    <Grid
      container
      id="settings"
      // A wrapping column is as wide as its widest item, so the scrollable tab strip would
      // stretch every card past the screen edge. Keep it a plain, shrinkable stack.
      sx={{ flexDirection: 'column', flexWrap: 'nowrap', padding: '10px', gap: 1, minWidth: 0 }}
    >
      <Grid>
        <SettingsStatus />
      </Grid>
      <Box sx={{ borderBottom: 1, borderColor: 'divider' }}>
        <Tabs
          value={active}
          onChange={(event, id) => select(id)}
          variant="scrollable"
          scrollButtons="auto"
          aria-label={t('settings.groups.label')}
        >
          {GROUPS.map(({ id }) => (
            <Tab key={id} value={id} label={t(`settings.groups.${id}`)} />
          ))}
        </Tabs>
      </Box>
      {group.cards.map((Card, index) => (
        <Grid key={`${group.id}-${index}`}>
          <Card />
        </Grid>
      ))}
    </Grid>
  );
};

export default Settings;
