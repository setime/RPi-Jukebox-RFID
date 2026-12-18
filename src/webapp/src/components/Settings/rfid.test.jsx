import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsRfid from './rfid';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = key => key;
  return { useTranslation: () => ({ t }) };
});

const types = {
  rc522_spi: {
    label: 'RC522 (SPI)',
    interface: 'spi',
    installed: true,
    fields: [
      { key: 'spi_ce', kind: 'int', default: 0, min: 0, max: 1 },
      { key: 'mode_legacy', kind: 'bool', default: false },
    ],
  },
};

const backend = ({ readers = [], spiEnabled = true } = {}) => (command) => {
  if (command === 'getReaderSettings') return Promise.resolve({ result: { readers, types } });
  if (command === 'getInterfaceStatus') {
    return Promise.resolve({ result: { spi: { available: true, enabled: spiEnabled } } });
  }
  return Promise.resolve({ result: {} });
};

beforeEach(() => request.mockReset());

test('shows the configured reader and keeps Apply disabled until something changes', async () => {
  request.mockImplementation(backend({
    readers: [{ key: 'read_00', module: 'rc522_spi', supported: true, config: { spi_ce: 1 } }],
  }));
  render(<SettingsRfid />);

  expect(await screen.findByLabelText('settings.rfid.fields.spi_ce')).toHaveValue(1);
  expect(screen.getByText('settings.rfid.apply').closest('button')).toBeDisabled();
});

test('saving a changed value stores the full config and offers a service restart', async () => {
  request.mockImplementation(backend({
    readers: [{ key: 'read_00', module: 'rc522_spi', supported: true, config: { spi_ce: 0 } }],
  }));
  render(<SettingsRfid />);

  await userEvent.click(await screen.findByLabelText('settings.rfid.fields.mode_legacy'));
  await userEvent.click(screen.getByText('settings.rfid.apply'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('setReader', {
    module: 'rc522_spi',
    config: { spi_ce: 0, mode_legacy: true },
  }));
  expect(request).not.toHaveBeenCalledWith('enableInterface', expect.anything());
  await userEvent.click(await screen.findByText('settings.rfid.restart-now'));
  expect(request).toHaveBeenCalledWith('restartService');
});

test('a disabled SPI interface is enabled first and a reboot is offered', async () => {
  request.mockImplementation(backend({ spiEnabled: false }));
  render(<SettingsRfid />);

  await userEvent.click(await screen.findByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'RC522 (SPI)' }));
  await userEvent.click(screen.getByText('settings.rfid.apply'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('enableInterface', { name: 'spi' }));
  await userEvent.click(await screen.findByText('settings.rfid.reboot-now'));
  expect(request).toHaveBeenCalledWith('reboot');
});

test('selecting no reader removes it', async () => {
  request.mockImplementation(backend({
    readers: [{ key: 'read_00', module: 'rc522_spi', supported: true, config: { spi_ce: 0 } }],
  }));
  render(<SettingsRfid />);

  await userEvent.click(await screen.findByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'settings.rfid.none' }));
  await userEvent.click(screen.getByText('settings.rfid.apply'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('setReader', { module: 'none', config: {} }));
});

test('shows the backend error when saving fails', async () => {
  request.mockImplementation((command) => (
    command === 'setReader'
      ? Promise.resolve({ error: new Error('disk full') })
      : backend()(command)
  ));
  render(<SettingsRfid />);

  await userEvent.click(await screen.findByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'RC522 (SPI)' }));
  await userEvent.click(screen.getByText('settings.rfid.apply'));

  expect(await screen.findByText('disk full')).toBeInTheDocument();
});
