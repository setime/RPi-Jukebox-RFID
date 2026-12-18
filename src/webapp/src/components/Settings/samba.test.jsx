import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsSamba from './samba';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = key => key; // stable identity, like the real i18next `t`
  return { useTranslation: () => ({ t }) };
});

const status = (enabled, installed = true) => Promise.resolve({ result: { enabled, installed } });

beforeEach(() => request.mockReset());

test('enabling asks for a password and sends it to the backend', async () => {
  request.mockImplementation((command) => (
    command === 'getSambaStatus' ? status(false) : status(true)
  ));
  render(<SettingsSamba />);

  await userEvent.click(await screen.findByRole('switch'));
  const enable = screen.getByText('settings.samba.enable').closest('button');
  expect(enable).toBeDisabled();
  await userEvent.type(screen.getByLabelText('settings.samba.password-label'), 'long-enough-1');
  await userEvent.click(enable);

  await waitFor(() => expect(request).toHaveBeenCalledWith('setSamba', {
    enabled: true,
    password: 'long-enough-1',
  }));
  await waitFor(() => expect(screen.getByRole('switch')).toBeChecked());
});

test('disabling needs no password', async () => {
  request.mockImplementation((command) => (
    command === 'getSambaStatus' ? status(true) : status(false)
  ));
  render(<SettingsSamba />);

  await waitFor(() => expect(screen.getByRole('switch')).toBeChecked());
  await userEvent.click(screen.getByRole('switch'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('setSamba', {
    enabled: false,
    password: null,
  }));
});

test('shows the error returned by the helper', async () => {
  request.mockImplementation((command) => (
    command === 'getSambaStatus'
      ? status(true)
      : Promise.resolve({ error: new Error('Could not enable smbd.') })
  ));
  render(<SettingsSamba />);

  await waitFor(() => expect(screen.getByRole('switch')).toBeChecked());
  await userEvent.click(screen.getByRole('switch'));

  expect(await screen.findByText('Could not enable smbd.')).toBeInTheDocument();
});

test('switch is disabled when Samba is not installed', async () => {
  request.mockImplementation(() => status(false, false));
  render(<SettingsSamba />);

  await waitFor(() => expect(request).toHaveBeenCalled());
  expect(screen.getByRole('switch')).toBeDisabled();
});
