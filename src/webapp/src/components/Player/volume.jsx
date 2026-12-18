import { useContext, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import Grid from '@mui/material/Grid';
import IconButton from '@mui/material/IconButton';
import Slider from '@mui/material/Slider';
import VolumeDownIcon from '@mui/icons-material/VolumeDown';
import VolumeMuteIcon from '@mui/icons-material/VolumeMute';
import VolumeOffIcon from '@mui/icons-material/VolumeOff';
import VolumeUpIcon from '@mui/icons-material/VolumeUp';
import { useTheme } from '@mui/material/styles';

import PubSubContext from '../../context/pubsub/context';
import request from '../../utils/request';

// The backend may not be reachable yet when the page loads (e.g. the daemon is
// still starting). Keep asking instead of leaving the slider at 0 and locked.
export const VOLUME_RETRY_MS = 2000;
export const VOLUME_MAX_ATTEMPTS = 30;
const isNumber = (value) => typeof value === 'number' && Number.isFinite(value);

const Volume = () => {
  const theme = useTheme();
  const { t } = useTranslation();
  const { state } = useContext(PubSubContext);
  const { 'volume.level': { volume, mute } = {} } = state;

  const [isChangingVolume, setIsChangingVolume] = useState(false);
  const [_volume, setVolume] = useState(0);
  const [volumeMute, setVolumeMute] = useState(false);
  const [maxVolume, setMaxVolume] = useState(100);
  const [volumeStep] = useState(1);

  const toggleVolumeMute = () => {
    setVolumeMute(!volumeMute);
    request('toggleMuteVolume', { mute: !volumeMute });
  };

  // Use the value MUI hands over: for clicks and key presses, change and commit
  // fire in the same event, so the `_volume` state is still the previous value.
  const updateVolume = (event, committedVolume) => {
    request('setVolume', { volume: Math.min(committedVolume, maxVolume) });
    // Delay the next command to avoid jumping slide control
    setTimeout(() => setIsChangingVolume(false), 500);
  }

  const handleVolumeChange = (event, newVolume) => {
    setIsChangingVolume(true);
    if (newVolume <= maxVolume) {
      setVolume(newVolume);
    }
  }

  useEffect(() => {
    // Only trigger API when not dragging volume bar
    if (volume !== undefined && mute !== undefined && !isChangingVolume) {
      setVolume(volume);
      setVolumeMute(!!mute);
    }
  }, [isChangingVolume, volume, mute]);

  useEffect(() => {
    let cancelled = false;
    let retryTimer;

    const load = async (attempt = 0) => {
      const [{ result: currentVolume }, { result: currentMax }] = await Promise.all([
        request('getVolume'),
        request('getMaxVolume'),
      ]);
      if (cancelled) return;

      if (isNumber(currentVolume)) setVolume(currentVolume);
      if (isNumber(currentMax)) setMaxVolume(currentMax);

      const complete = isNumber(currentVolume) && isNumber(currentMax);
      if (!complete && attempt + 1 < VOLUME_MAX_ATTEMPTS) {
        retryTimer = setTimeout(() => load(attempt + 1), VOLUME_RETRY_MS);
      }
    };

    load();
    return () => {
      cancelled = true;
      clearTimeout(retryTimer);
    };
  }, []);

  const labelIcon = () => (
    volumeMute
      ? t('player.volume.unmute')
      : t('player.volume.mute')
  );

  return (
    <Grid
      container
      sx={{ alignItems: 'center', width: '100%' }}
    >
      <Grid sx={{ marginRight: theme.spacing(1) }}>
        <IconButton
          aria-label={labelIcon()}
          onClick={toggleVolumeMute}
          title={labelIcon()}
        >
          {volumeMute && <VolumeOffIcon />}
          {!volumeMute && _volume === 0 && <VolumeMuteIcon />}
          {!volumeMute && _volume > 0 && _volume < 50 && <VolumeDownIcon />}
          {!volumeMute && _volume >= 50 && <VolumeUpIcon />}
        </IconButton>
      </Grid>
      <Grid size="grow" sx={{ marginTop: theme.spacing(1) }}>
        <Slider
          aria-labelledby={t('player.volume.slider')}
          onChange={handleVolumeChange}
          onChangeCommitted={updateVolume}
          disabled={!!volumeMute}
          marks={[ { value: maxVolume } ]}
          step={volumeStep}
          value={_volume}
          valueLabelDisplay="auto"
        />
      </Grid>
    </Grid>
  );
}

export default Volume;
