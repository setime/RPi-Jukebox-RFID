import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsNetwork from './network';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = key => key; // stable identity, like the real i18next `t`
  return { useTranslation: () => ({ t }) };
});

const config = (overrides = {}) => ({
  supported: true,
  interface: 'wlan0',
  connection: 'home',
  static: false,
  ip: '',
  prefix: 24,
  gateway: '',
  dns: '',
  ipv6: true,
  current_ip: '192.168.0.82',
  ...overrides,
});

const backend = (current) => (command) => {
  if (command === 'getNetworkConfig') return Promise.resolve({ result: current });
  return Promise.resolve({ result: 'ok' });
};

const staticSwitch = () => screen.getByLabelText('settings.network.static-ip');
const ipv6Switch = () => screen.getByLabelText('settings.network.ipv6');
const details = () => screen.getByRole('button', { name: 'settings.network.static-details' });

beforeEach(() => request.mockReset());

test('switches mirror the backend: DHCP is off, IPv6 enabled is on', async () => {
  request.mockImplementation(backend(config({ static: false, ipv6: true })));
  render(<SettingsNetwork />);

  await waitFor(() => expect(staticSwitch()).toBeEnabled());
  expect(staticSwitch()).not.toBeChecked();
  expect(ipv6Switch()).toBeChecked();
});

test('a static address with IPv6 disabled shows static on and IPv6 off', async () => {
  request.mockImplementation(backend(config({
    static: true, ip: '192.168.0.50', gateway: '192.168.0.1', ipv6: false,
  })));
  render(<SettingsNetwork />);

  await waitFor(() => expect(staticSwitch()).toBeEnabled());
  expect(staticSwitch()).toBeChecked();
  expect(ipv6Switch()).not.toBeChecked();
});

test('the triangle reveals the static IP fields, which stay disabled while static is off', async () => {
  request.mockImplementation(backend(config()));
  render(<SettingsNetwork />);
  await waitFor(() => expect(staticSwitch()).toBeEnabled());

  expect(details()).toHaveAttribute('aria-expanded', 'false');
  await userEvent.click(details());

  expect(details()).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByLabelText('settings.network.ip')).toBeDisabled();
  await userEvent.click(details());
  expect(details()).toHaveAttribute('aria-expanded', 'false');
});

test('turning static on expands the details and enables the fields', async () => {
  request.mockImplementation(backend(config({ current_ip: '192.168.0.82' })));
  render(<SettingsNetwork />);
  await waitFor(() => expect(staticSwitch()).toBeEnabled());

  await userEvent.click(staticSwitch());

  expect(details()).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByLabelText('settings.network.ip')).toBeEnabled();
  expect(screen.getByLabelText('settings.network.ip')).toHaveValue('192.168.0.82');
});

test('applying sends exactly what the switches show', async () => {
  request.mockImplementation(backend(config({ static: false, ipv6: true })));
  render(<SettingsNetwork />);
  await waitFor(() => expect(staticSwitch()).toBeEnabled());

  await userEvent.click(ipv6Switch());
  await userEvent.click(screen.getByText('settings.network.apply'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('setNetworkConfig', expect.objectContaining({
    static: false,
    ipv6: false,
  })));
});

test('static needs valid addresses before it can be applied', async () => {
  request.mockImplementation(backend(config({ current_ip: '192.168.0.82' })));
  render(<SettingsNetwork />);
  await waitFor(() => expect(staticSwitch()).toBeEnabled());

  await userEvent.click(staticSwitch());
  const apply = screen.getByText('settings.network.apply').closest('button');
  expect(apply).toBeDisabled();

  await userEvent.type(screen.getByLabelText('settings.network.gateway'), '192.168.0.1');
  expect(apply).toBeEnabled();
  await userEvent.click(apply);

  await waitFor(() => expect(request).toHaveBeenCalledWith('setNetworkConfig', expect.objectContaining({
    static: true,
    ip: '192.168.0.82',
    gateway: '192.168.0.1',
    ipv6: true,
  })));
});

test('unsupported systems show a notice instead of switches', async () => {
  request.mockImplementation(backend({ supported: false }));
  render(<SettingsNetwork />);

  expect(await screen.findByText('settings.network.not-supported')).toBeInTheDocument();
  expect(screen.queryByLabelText('settings.network.ipv6')).not.toBeInTheDocument();
});

test('the static IP details open directly below the static row, above IPv6', async () => {
  request.mockImplementation(backend(config()));
  render(<SettingsNetwork />);
  await waitFor(() => expect(staticSwitch()).toBeEnabled());

  const before = (first, second) => Boolean(
    first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING,
  );
  const fields = [
    'settings.network.ip',
    'settings.network.prefix',
    'settings.network.gateway',
    'settings.network.dns',
  ].map(label => screen.getByLabelText(label));

  fields.forEach((field) => {
    expect(before(staticSwitch(), field)).toBe(true);
    expect(before(field, ipv6Switch())).toBe(true);
  });
});
