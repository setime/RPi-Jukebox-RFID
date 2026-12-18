import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsAutoHotspot from './autohotspot';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: key => key }),
}));

const status = (overrides = {}) => ({
  available: true, configured: false, enabled: false, active: false, ssid: '', ip: '10.42.0.1',
  ...overrides,
});

const answers = (initial, onSet) => (command, kwargs) => {
  if (command === 'getHotspotStatus') return Promise.resolve({ result: initial });
  if (command === 'setHotspot') return onSet(kwargs);
  return Promise.resolve({ result: {} });
};

beforeEach(() => {
  request.mockReset();
});

test('explains that the hotspot is unavailable without NetworkManager', async () => {
  request.mockImplementation(answers(status({ available: false }), vi.fn()));
  render(<SettingsAutoHotspot />);

  expect(await screen.findByText('settings.autohotspot.unavailable')).toBeInTheDocument();
  expect(screen.queryByText('settings.autohotspot.apply')).not.toBeInTheDocument();
});

test('shows the real backend error when loading fails', async () => {
  request.mockResolvedValue({ error: 'Method not found' });
  render(<SettingsAutoHotspot />);

  expect(await screen.findByText('Method not found')).toBeInTheDocument();
});

test('enabling saves the name and password and keeps the fixed address visible', async () => {
  const onSet = vi.fn(kwargs => Promise.resolve({
    result: status({ configured: true, enabled: true, ssid: kwargs.ssid }),
  }));
  request.mockImplementation(answers(status(), onSet));
  render(<SettingsAutoHotspot />);

  await userEvent.click(await screen.findByRole('switch'));
  expect(screen.getByText('settings.autohotspot.ip')).toBeInTheDocument();
  const apply = screen.getByText('settings.autohotspot.apply').closest('button');
  expect(apply).toBeDisabled();

  await userEvent.clear(screen.getByLabelText('settings.autohotspot.ssid'));
  await userEvent.type(screen.getByLabelText('settings.autohotspot.ssid'), 'My Box');
  await userEvent.type(screen.getByLabelText('settings.autohotspot.password'), 'secret-pass');
  await userEvent.click(apply);

  await waitFor(() => expect(onSet).toHaveBeenCalledWith({
    enabled: true, ssid: 'My Box', password: 'secret-pass',
  }));
  expect(await screen.findByText('settings.autohotspot.saved')).toBeInTheDocument();
});

test('an enabled hotspot keeps its password until a new one is typed', async () => {
  request.mockImplementation(answers(
    status({ configured: true, enabled: true, ssid: 'Box' }),
    vi.fn(),
  ));
  render(<SettingsAutoHotspot />);

  expect(await screen.findByText('settings.autohotspot.keep-password')).toBeInTheDocument();
  expect(screen.getByText('settings.autohotspot.apply').closest('button')).toBeDisabled();

  await userEvent.type(screen.getByLabelText('settings.autohotspot.ssid'), '2');
  // A changed name needs a password again, because the old one cannot be read back.
  expect(screen.getByText('settings.autohotspot.apply').closest('button')).toBeDisabled();
});

test('disabling sends no password', async () => {
  const onSet = vi.fn(() => Promise.resolve({ result: status({ configured: true }) }));
  request.mockImplementation(answers(
    status({ configured: true, enabled: true, ssid: 'Box' }),
    onSet,
  ));
  render(<SettingsAutoHotspot />);

  await userEvent.click(await screen.findByRole('switch'));
  await userEvent.click(screen.getByText('settings.autohotspot.apply'));

  await waitFor(() => expect(onSet).toHaveBeenCalledWith({ enabled: false, ssid: null, password: null }));
});
