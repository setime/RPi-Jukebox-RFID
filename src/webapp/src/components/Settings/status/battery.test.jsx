import { render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';

import PubSubContext from '../../../context/pubsub/context';
import StatusBattery from './battery';

vi.mock('react-i18next', () => {
  // Echo the key (plus interpolation defaults) so the tests see which text is used
  const t = (key) => key;
  return { useTranslation: () => ({ t }) };
});

const renderBattery = (state) => render(
  <PubSubContext.Provider value={{ state, setState: vi.fn() }}>
    <StatusBattery />
  </PubSubContext.Provider>,
);

const loaded = { 'core.plugins.loaded': { battmon: [] } };

test('renders nothing without a battery monitor plugin', () => {
  const { container } = renderBattery({ batt_status: { soc: 50, charging: 0 } });
  expect(container).toBeEmptyDOMElement();
});

test('shows a loading state until the first status arrives', () => {
  renderBattery(loaded);
  expect(screen.getByText('general.loading ...')).toBeInTheDocument();
});

test('simple monitors keep the plain charging / not charging text', () => {
  renderBattery({ ...loaded, batt_status: { soc: 80, charging: 1, voltage: 3900 } });

  expect(screen.getByText('80%')).toBeInTheDocument();
  expect(screen.getByText('settings.status.battery.charging')).toBeInTheDocument();
  expect(screen.getByText('3.90 V')).toBeInTheDocument();
  expect(screen.queryByText('settings.status.battery.input')).not.toBeInTheDocument();
});

test('0 % is shown as 0 %, not as loading', () => {
  renderBattery({ ...loaded, batt_status: { soc: 0, charging: 0 } });
  expect(screen.getByText('0%')).toBeInTheDocument();
});

test('a charger reports state, voltage, input and current', () => {
  renderBattery({
    ...loaded,
    batt_status: {
      soc: 85,
      charging: 1,
      voltage: 4124,
      charge_state: 'fast-charge',
      vbus_mv: 5000,
      input_source: 'usb-dcp',
      charge_current_ma: 850,
      ntc: 'normal',
      faults: [],
    },
  });

  expect(screen.getByText('85%')).toBeInTheDocument();
  expect(screen.getByText('settings.status.battery.states.fast-charge')).toBeInTheDocument();
  expect(screen.getByText('4.12 V')).toBeInTheDocument();
  expect(screen.getByText('5.00 V (settings.status.battery.sources.usb-dcp)')).toBeInTheDocument();
  expect(screen.getByText('850 mA')).toBeInTheDocument();
  // Nothing wrong: no temperature line, no warning
  expect(screen.queryByText('settings.status.battery.temperature')).not.toBeInTheDocument();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

test('on battery power there is no input voltage and no charge current', () => {
  renderBattery({
    ...loaded,
    batt_status: {
      soc: 60, charging: 0, voltage: 3800, charge_state: 'not-charging', vbus_mv: 0,
      input_source: 'none', charge_current_ma: 0, ntc: 'normal', faults: [],
    },
  });

  expect(screen.getByText('settings.status.battery.states.not-charging')).toBeInTheDocument();
  expect(screen.getByText('settings.status.battery.on-battery')).toBeInTheDocument();
  expect(screen.queryByText('settings.status.battery.charge-current')).not.toBeInTheDocument();
});

test('an unusual battery temperature and faults are called out', () => {
  renderBattery({
    ...loaded,
    batt_status: {
      soc: 40, charging: 0, voltage: 3700, charge_state: 'not-charging', vbus_mv: 5000,
      input_source: 'usb-sdp', charge_current_ma: 0, ntc: 'hot',
      faults: ['thermal-shutdown', 'safety-timer'],
    },
  });

  expect(screen.getByText('settings.status.battery.ntc.hot')).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent(
    'settings.status.battery.faults.thermal-shutdown, settings.status.battery.faults.safety-timer',
  );
});

test('a progress bar shows the charge level', () => {
  renderBattery({ ...loaded, batt_status: { soc: 42, charging: 0 } });
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '42');
});

test('no progress bar before the first status arrives', () => {
  renderBattery(loaded);
  expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
});
