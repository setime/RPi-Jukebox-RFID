import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  CardHeader,
  Collapse,
  Divider,
  FormControlLabel,
  FormGroup,
  Grid,
  IconButton,
  TextField,
} from '@mui/material';

import ArrowDropDownIcon from '@mui/icons-material/ArrowDropDown';

import { SwitchWithLoader } from '../general';

import request from '../../utils/request';

const ipv4Pattern = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
const isIpv4 = (value) => ipv4Pattern.test(value.trim());

const switchLabelSx = { justifyContent: 'space-between', marginLeft: '0' };

const SettingsNetwork = () => {
  const { t } = useTranslation();
  const [isLoading, setIsLoading] = useState(true);
  const [isApplying, setIsApplying] = useState(false);
  const [config, setConfig] = useState(undefined);
  const [form, setForm] = useState({ static: false, ip: '', prefix: 24, gateway: '', dns: '', ipv6: true });
  const [message, setMessage] = useState(undefined);
  // The address fields sit behind the "static IP" row; the triangle reveals them.
  const [isExpanded, setIsExpanded] = useState(false);

  const load = useCallback(async () => {
    setIsLoading(true);
    const { result, error } = await request('getNetworkConfig');
    if (error || !result) {
      setConfig({ supported: false });
    } else {
      setConfig(result);
      if (result.supported) {
        setForm({
          static: result.static,
          // Prefill with the current address so enabling static IP starts from a working setup
          ip: result.ip || result.current_ip || '',
          prefix: result.prefix || 24,
          gateway: result.gateway,
          dns: result.dns,
          ipv6: result.ipv6,
        });
      }
    }
    setIsLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const update = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  const prefix = Number(form.prefix);
  const dnsList = form.dns.split(/[,;\s]+/).filter(Boolean);
  const staticValid = isIpv4(form.ip) && isIpv4(form.gateway)
    && Number.isInteger(prefix) && prefix >= 1 && prefix <= 30
    && dnsList.every(isIpv4);
  const canApply = !isApplying && (!form.static || staticValid);

  const apply = async () => {
    setIsApplying(true);
    setMessage(undefined);
    const { result, error } = await request('setNetworkConfig', {
      static: form.static,
      ip: form.ip.trim(),
      prefix,
      gateway: form.gateway.trim(),
      dns: dnsList.join(','),
      ipv6: form.ipv6,
    });
    const failure = error || (result && result.error);
    if (failure) {
      const detail = failure.message || (failure.error && failure.error.message) || '';
      setMessage({ severity: 'error', text: `${t('settings.network.failed')}${detail ? `: ${detail}` : ''}` });
    } else {
      setMessage({ severity: 'success', text: t('settings.network.applied') });
    }
    setIsApplying(false);
  };

  const supported = config && config.supported;

  return (
    <Card>
      <CardHeader
        title={t('settings.network.title')}
        subheader={supported && t('settings.network.current', { ip: config.current_ip, interface: config.interface })}
      />
      <Divider />
      <CardContent>
        {!isLoading && !supported && (
          <Alert severity="warning">{t('settings.network.not-supported')}</Alert>
        )}
        {supported && (
          <Grid container spacing={2} sx={{ flexDirection: 'column' }}>
            <Grid>
              <FormGroup>
                <Box sx={{ display: 'flex', alignItems: 'center' }}>
                  <IconButton
                    size="small"
                    edge="start"
                    aria-label={t('settings.network.static-details')}
                    aria-expanded={isExpanded}
                    onClick={() => setIsExpanded(!isExpanded)}
                    sx={{
                      // Points right when collapsed, down when expanded
                      transform: isExpanded ? 'none' : 'rotate(-90deg)',
                      transition: 'transform 0.2s',
                    }}
                  >
                    <ArrowDropDownIcon />
                  </IconButton>
                  <FormControlLabel
                    sx={{ ...switchLabelSx, flexGrow: 1 }}
                    control={
                      <SwitchWithLoader
                        isLoading={isLoading || isApplying}
                        checked={form.static}
                        onChange={(e) => {
                          setForm({ ...form, static: e.target.checked });
                          if (e.target.checked) setIsExpanded(true);
                        }}
                      />
                    }
                    label={t('settings.network.static-ip')}
                    labelPlacement="start"
                  />
                </Box>
                  <Collapse in={isExpanded}>
                    <Grid container spacing={2} sx={{ flexDirection: 'column', paddingTop: 1, paddingBottom: 1, paddingLeft: 4 }}>
                      <Grid>
                        <TextField
                          fullWidth
                          size="small"
                          disabled={!form.static}
                          label={t('settings.network.ip')}
                          value={form.ip}
                          onChange={update('ip')}
                          error={form.static && form.ip !== '' && !isIpv4(form.ip)}
                          slotProps={{ htmlInput: { inputMode: 'decimal' } }}
                        />
                      </Grid>
                      <Grid>
                        <TextField
                          fullWidth
                          size="small"
                          disabled={!form.static}
                          type="number"
                          label={t('settings.network.prefix')}
                          value={form.prefix}
                          onChange={update('prefix')}
                          error={form.static && !(prefix >= 1 && prefix <= 30)}
                          slotProps={{ htmlInput: { min: 1, max: 30 } }}
                        />
                      </Grid>
                      <Grid>
                        <TextField
                          fullWidth
                          size="small"
                          disabled={!form.static}
                          label={t('settings.network.gateway')}
                          value={form.gateway}
                          onChange={update('gateway')}
                          error={form.static && form.gateway !== '' && !isIpv4(form.gateway)}
                        />
                      </Grid>
                      <Grid>
                        <TextField
                          fullWidth
                          size="small"
                          disabled={!form.static}
                          label={t('settings.network.dns')}
                          value={form.dns}
                          onChange={update('dns')}
                          error={form.static && !dnsList.every(isIpv4)}
                        />
                      </Grid>
                    </Grid>
                  </Collapse>
                <FormControlLabel
                  sx={switchLabelSx}
                  control={
                    <SwitchWithLoader
                      isLoading={isLoading || isApplying}
                      checked={form.ipv6}
                      onChange={(e) => setForm({ ...form, ipv6: e.target.checked })}
                    />
                  }
                  label={t('settings.network.ipv6')}
                  labelPlacement="start"
                />
              </FormGroup>
            </Grid>
            {message && (
              <Grid><Alert severity={message.severity}>{message.text}</Alert></Grid>
            )}
            <Grid>
              <Button variant="contained" disabled={!canApply} onClick={apply}>
                {isApplying ? t('settings.network.applying') : t('settings.network.apply')}
              </Button>
            </Grid>
          </Grid>
        )}
      </CardContent>
    </Card>
  );
};

export default SettingsNetwork;
