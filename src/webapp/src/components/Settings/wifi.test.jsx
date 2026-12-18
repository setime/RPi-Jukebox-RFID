import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsWifi, { isPasswordValid, isSsidValid } from './wifi';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = (key, values) => (values ? `${key} ${JSON.stringify(values)}` : key);
  return { useTranslation: () => ({ t }) };
});

const home = { uuid: 'u-1', ssid: 'Home', secured: true, hidden: false, priority: 0, active: true };
const office = { uuid: 'u-2', ssid: 'Office', secured: true, hidden: true, priority: 0, active: false };

beforeEach(() => request.mockReset());

test('lists the saved networks and marks the connected one', async () => {
  request.mockResolvedValue({ result: [home, office] });
  render(<SettingsWifi />);

  expect(await screen.findByText('Home')).toBeInTheDocument();
  expect(screen.getByText('Office')).toBeInTheDocument();
  expect(screen.getByText('settings.wifi.connected')).toBeInTheDocument();
  // Only the network that is not active can be switched to
  expect(screen.getAllByRole('button', { name: 'settings.wifi.connect' })).toHaveLength(1);
});

test('shows a hint when nothing is saved', async () => {
  request.mockResolvedValue({ result: [] });
  render(<SettingsWifi />);

  expect(await screen.findByText('settings.wifi.none')).toBeInTheDocument();
});

test('adding a network sends name, password and hidden flag, then clears the form', async () => {
  request.mockImplementation((command) => Promise.resolve(
    { result: command === 'addWifiNetwork' ? [home, office] : [home] },
  ));
  render(<SettingsWifi />);
  await screen.findByText('Home');

  await userEvent.type(screen.getByLabelText('settings.wifi.ssid'), 'Office');
  await userEvent.type(screen.getByLabelText('settings.wifi.password'), 'secret-pass1');
  await userEvent.click(screen.getByLabelText('settings.wifi.hidden'));
  await userEvent.click(screen.getByRole('button', { name: 'settings.wifi.add' }));

  await waitFor(() => expect(request).toHaveBeenCalledWith(
    'addWifiNetwork', { ssid: 'Office', password: 'secret-pass1', hidden: true },
  ));
  expect(await screen.findByText('Office')).toBeInTheDocument();
  expect(screen.getByLabelText('settings.wifi.ssid')).toHaveValue('');
  expect(screen.getByLabelText('settings.wifi.password')).toHaveValue('');
});

test('the add button needs a valid name and password', async () => {
  request.mockResolvedValue({ result: [] });
  render(<SettingsWifi />);
  await screen.findByText('settings.wifi.none');
  const add = screen.getByRole('button', { name: 'settings.wifi.add' });

  expect(add).toBeDisabled();
  await userEvent.type(screen.getByLabelText('settings.wifi.ssid'), 'Cafe');
  expect(add).toBeEnabled(); // open network
  await userEvent.type(screen.getByLabelText('settings.wifi.password'), 'short');
  expect(add).toBeDisabled();
});

test('removing and connecting use the network uuid', async () => {
  request.mockResolvedValue({ result: [home, office] });
  render(<SettingsWifi />);
  await screen.findByText('Home');

  await userEvent.click(screen.getByRole('button', { name: 'settings.wifi.connect' }));
  await waitFor(() => expect(request).toHaveBeenCalledWith('connectWifiNetwork', { uuid: 'u-2' }));

  request.mockResolvedValue({ result: [home] });
  await userEvent.click(screen.getByRole('button', { name: /settings\.wifi\.remove.*Office/ }));
  await waitFor(() => expect(request).toHaveBeenCalledWith('removeWifiNetwork', { uuid: 'u-2' }));
  await waitFor(() => expect(screen.queryByText('Office')).not.toBeInTheDocument());
});

test('a failing change is reported', async () => {
  request.mockImplementation((command) => Promise.resolve(
    command === 'getWifiNetworks' ? { result: [home] } : { error: { message: 'Wi-Fi password must be 8-63 characters long.' } },
  ));
  render(<SettingsWifi />);
  await screen.findByText('Home');

  await userEvent.click(screen.getByRole('button', { name: /settings\.wifi\.remove/ }));

  expect(await screen.findByText('Wi-Fi password must be 8-63 characters long.')).toBeInTheDocument();
});

test('scan results are offered as network names', async () => {
  request.mockImplementation((command) => Promise.resolve({
    result: command === 'scanWifiNetworks' ? [{ ssid: 'Neighbour', signal: 70, secured: true }] : [],
  }));
  render(<SettingsWifi />);
  await screen.findByText('settings.wifi.none');

  await userEvent.click(screen.getByRole('button', { name: 'settings.wifi.scan' }));
  await userEvent.click(screen.getByLabelText('settings.wifi.ssid'));
  await userEvent.click(await screen.findByText('Neighbour'));

  expect(screen.getByLabelText('settings.wifi.ssid')).toHaveValue('Neighbour');
});

test('validation rules', () => {
  expect(isSsidValid('Home')).toBe(true);
  expect(isSsidValid('')).toBe(false);
  expect(isSsidValid('x'.repeat(33))).toBe(false);
  expect(isSsidValid('ä'.repeat(17))).toBe(false); // 34 bytes
  expect(isSsidValid('bad\nname')).toBe(false);
  expect(isPasswordValid('')).toBe(true);
  expect(isPasswordValid('1234567')).toBe(false);
  expect(isPasswordValid('12345678')).toBe(true);
  expect(isPasswordValid('p'.repeat(64))).toBe(false);
  expect(isPasswordValid('pässword1')).toBe(false);
});
