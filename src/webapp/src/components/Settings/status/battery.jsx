import { useContext, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Avatar,
  LinearProgress,
  List,
  ListItem,
  ListItemAvatar,
  ListItemText,
} from '@mui/material';

import BatteryIcon from '../helpers/battery-icon';
import PubSubContext from '../../../context/pubsub/context';
import { pluginIsLoaded } from '../../../utils/utils';

const volts = (millivolts) => `${(millivolts / 1000).toFixed(2)} V`;

const levelColor = (soc, charging) => {
  if (charging) return 'success';
  if (soc <= 15) return 'error';
  if (soc <= 30) return 'warning';
  return 'primary';
};

const StatusBattery = () => {
  const { t } = useTranslation();

  const { state: {
    'core.plugins.loaded': plugins,
    'batt_status': {
      soc,
      charging,
      voltage,
      // The fields below are only published by chargers that report them (e.g. BQ25895)
      charge_state: chargeState,
      vbus_mv: vbus,
      input_source: inputSource,
      charge_current_ma: chargeCurrent,
      ntc,
      faults = [],
    } = {}
  } } = useContext(PubSubContext);

  const [batteryPluginAvaialble, setBatteryPluginAvailability] = useState(false);

  const hasSoc = soc !== undefined;
  const hasChargerDetails = chargeState !== undefined;

  const chargingStatusLabel = () => {
    if (hasSoc) {
      if (hasChargerDetails) return t(`settings.status.battery.states.${chargeState}`);
      if (charging) return t('settings.status.battery.charging');
      return t('settings.status.battery.not-charging');
    }

    return t('settings.status.battery.title');
  };

  // One line per fact; only what the charger actually reported
  const details = [];
  if (voltage !== undefined) {
    details.push({ key: 'voltage', label: t('settings.status.battery.voltage'), value: volts(voltage) });
  }
  if (hasChargerDetails) {
    details.push({
      key: 'input',
      label: t('settings.status.battery.input'),
      value: vbus > 0
        ? `${volts(vbus)} (${t(`settings.status.battery.sources.${inputSource}`)})`
        : t('settings.status.battery.on-battery'),
    });
    if (chargeCurrent > 0) {
      details.push({
        key: 'current',
        label: t('settings.status.battery.charge-current'),
        value: `${chargeCurrent} mA`,
      });
    }
    if (ntc && ntc !== 'normal') {
      details.push({
        key: 'temperature',
        label: t('settings.status.battery.temperature'),
        value: t(`settings.status.battery.ntc.${ntc}`, { defaultValue: ntc }),
      });
    }
  }

  useEffect(() => {
    if (pluginIsLoaded(plugins, 'battmon')) {
      setBatteryPluginAvailability(true);
    }
  }, [plugins]);

  if (!batteryPluginAvaialble) return null;

  return (
    <>
      <ListItem disableGutters>
        <ListItemAvatar>
          <Avatar>
            <BatteryIcon soc={soc} charging={charging} />
          </Avatar>
        </ListItemAvatar>
        <ListItemText
          primary={hasSoc ? `${soc}%` : `${t('general.loading')} ...`}
          secondary={chargingStatusLabel()}
        />
      </ListItem>
      {hasSoc && (
        <LinearProgress
          variant="determinate"
          value={Math.max(0, Math.min(100, soc))}
          color={levelColor(soc, charging)}
          aria-label={t('settings.status.battery.title')}
          sx={{ height: 10, borderRadius: 5, marginBottom: 1.5 }}
        />
      )}
      {details.length > 0 && (
        // Indented to line up with the text next to the battery icon
        <List dense disablePadding sx={{ paddingLeft: 7, marginTop: -1, marginBottom: 1 }}>
          {details.map(({ key, label, value }) => (
            <ListItem key={key} disableGutters sx={{ paddingTop: 0, paddingBottom: 0 }}>
              <ListItemText
                primary={value}
                secondary={label}
                slotProps={{ primary: { variant: 'body2' } }}
              />
            </ListItem>
          ))}
        </List>
      )}
      {faults.length > 0 && (
        <Alert severity="warning" sx={{ marginBottom: 1 }}>
          {faults.map(fault => t(`settings.status.battery.faults.${fault}`, { defaultValue: fault })).join(', ')}
        </Alert>
      )}
    </>
  );
};

export default StatusBattery;
