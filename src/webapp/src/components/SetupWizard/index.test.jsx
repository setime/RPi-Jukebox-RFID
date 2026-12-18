import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SetupWizard from './index';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: key => key,
    i18n: { language: 'en', resolvedLanguage: 'en', changeLanguage: vi.fn() },
  }),
}));

const readerSettings = {
  readers: [],
  types: {
    rc522_spi: {
      label: 'RC522 (SPI)',
      interface: 'spi',
      installed: false,
      fields: [
        { key: 'spi_ce', kind: 'int', default: 0, min: 0, max: 1 },
        { key: 'pin_irq', kind: 'int', default: 24, min: 0, max: 27 },
      ],
    },
  },
};

const answers = (setupState, sambaEnabled = false) => (command) => {
  if (command === 'getSetupState') return Promise.resolve({ result: setupState });
  if (command === 'getHostname') return Promise.resolve({ result: 'raspberrypi' });
  if (command === 'getSambaStatus') {
    return Promise.resolve({ result: { installed: true, enabled: sambaEnabled } });
  }
  if (command === 'getHotspotStatus') {
    return Promise.resolve({
      result: { available: true, configured: false, enabled: false, active: false, ssid: '', ip: '10.42.0.1' },
    });
  }
  if (command === 'getReaderSettings') return Promise.resolve({ result: readerSettings });
  if (command === 'getInterfaceStatus') {
    return Promise.resolve({ result: { spi: { available: true, enabled: false } } });
  }
  return Promise.resolve({ result: {} });
};

beforeEach(() => {
  request.mockReset();
});

test('stays hidden once the setup is done', async () => {
  request.mockImplementation(answers({ done: true }));
  render(<SetupWizard />);

  await waitFor(() => expect(request).toHaveBeenCalledWith('getSetupState'));
  expect(screen.queryByText('setup.title')).not.toBeInTheDocument();
});

test('stays hidden when the backend state is unknown', async () => {
  request.mockResolvedValue({ error: new Error('offline') });
  render(<SetupWizard />);

  await waitFor(() => expect(request).toHaveBeenCalledWith('getSetupState'));
  expect(screen.queryByText('setup.title')).not.toBeInTheDocument();
});

test('skip marks the setup as done without applying anything', async () => {
  request.mockImplementation(answers({ done: false }));
  render(<SetupWizard />);

  await userEvent.click(await screen.findByText('setup.skip'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('completeSetup'));
  expect(request).not.toHaveBeenCalledWith('setHostname', expect.anything());
  await waitFor(() => expect(screen.queryByText('setup.title')).not.toBeInTheDocument());
});

test('walks through the steps, applies the settings and offers a restart', async () => {
  request.mockImplementation(answers({ done: false }));
  render(<SetupWizard />);

  await userEvent.click(await screen.findByText('setup.next'));

  const name = screen.getByLabelText('setup.name.label');
  await userEvent.clear(name);
  await userEvent.type(name, 'Kids Room');
  expect(screen.getByText('setup.next').closest('button')).toBeDisabled();
  await userEvent.clear(name);
  await userEvent.type(name, 'Kids-Room');
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).toHaveBeenCalledWith('setHostname', { name: 'kids-room' });

  await userEvent.click(await screen.findByLabelText('setup.sharing.label'));
  expect(screen.getByText('setup.next').closest('button')).toBeDisabled();
  await userEvent.type(screen.getByLabelText('settings.samba.password-label'), 'long-enough-1');
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).toHaveBeenCalledWith('setSamba', {
    enabled: true,
    password: 'long-enough-1',
  });

  // Hotspot left off: nothing is applied.
  await userEvent.click(await screen.findByText('setup.hotspot.text'));
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setHotspot', expect.anything());

  // No reader chosen: nothing is applied.
  await userEvent.click(await screen.findByText('setup.reader.text'));
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setReader', expect.anything());

  await userEvent.click(await screen.findByText('setup.finish.restart'));
  await waitFor(() => expect(request).toHaveBeenCalledWith('reboot'));
  expect(request).toHaveBeenCalledWith('completeSetup');
}, 20000);

test('shows the backend error and stays on the step when applying fails', async () => {
  request.mockImplementation((command) => {
    if (command === 'setHostname') return Promise.resolve({ error: new Error('helper missing') });
    return answers({ done: false })(command);
  });
  render(<SetupWizard />);

  await userEvent.click(await screen.findByText('setup.next'));
  const name = screen.getByLabelText('setup.name.label');
  await userEvent.clear(name);
  await userEvent.type(name, 'new-name');
  await userEvent.click(screen.getByText('setup.next'));

  expect(await screen.findByText('helper missing')).toBeInTheDocument();
  expect(screen.getByLabelText('setup.name.label')).toBeInTheDocument();
});

test('fresh installs go straight to the steps without the existing-config question', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);

  expect(await screen.findByText('setup.welcome.text')).toBeInTheDocument();
  expect(screen.queryByText('setup.existing.text')).not.toBeInTheDocument();
});

test('keeping an existing configuration changes nothing and finishes the wizard', async () => {
  request.mockImplementation(answers({ done: false, existing: true }));
  render(<SetupWizard />);

  expect(await screen.findByText('setup.existing.text')).toBeInTheDocument();
  expect(screen.queryByText('setup.next')).not.toBeInTheDocument();
  await userEvent.click(screen.getByText('setup.existing.keep'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('completeSetup'));
  for (const command of ['setHostname', 'setSamba', 'reboot']) {
    expect(request).not.toHaveBeenCalledWith(command, expect.anything());
  }
  await waitFor(() => expect(screen.queryByText('setup.title')).not.toBeInTheDocument());
});

test('reviewing walks through the steps and only applies what was changed', async () => {
  request.mockImplementation(answers({ done: false, existing: true }, true));
  render(<SetupWizard />);

  await userEvent.click(await screen.findByText('setup.existing.review'));
  expect(screen.getByText('setup.welcome.text')).toBeInTheDocument();
  await userEvent.click(screen.getByText('setup.next'));

  // Prefilled with the current name; continuing without edits applies nothing.
  expect(screen.getByLabelText('setup.name.label')).toHaveValue('raspberrypi');
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setHostname', expect.anything());

  // Samba is already on: no password needed to keep it, nothing is applied.
  expect(await screen.findByLabelText('setup.sharing.label')).toBeChecked();
  expect(screen.getByText('setup.next').closest('button')).toBeEnabled();
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setSamba', expect.anything());

  // Hotspot left off: nothing is applied.
  await userEvent.click(await screen.findByText('setup.hotspot.text'));
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setHotspot', expect.anything());

  // Reader is unchanged: nothing is applied.
  await userEvent.click(await screen.findByText('setup.reader.text'));
  await userEvent.click(screen.getByText('setup.next'));
  expect(request).not.toHaveBeenCalledWith('setReader', expect.anything());

  // No change means no restart is offered.
  expect(await screen.findByText('setup.finish.done')).toBeInTheDocument();
  await userEvent.click(screen.getByText('setup.finish.close'));
  await waitFor(() => expect(request).toHaveBeenCalledWith('completeSetup'));
});

test('reviewing can turn an existing Samba share off', async () => {
  request.mockImplementation(answers({ done: false, existing: true }, true));
  render(<SetupWizard />);

  await userEvent.click(await screen.findByText('setup.existing.review'));
  await userEvent.click(screen.getByText('setup.next'));
  await userEvent.click(screen.getByText('setup.next'));
  await userEvent.click(await screen.findByLabelText('setup.sharing.label'));
  await userEvent.click(screen.getByText('setup.next'));

  expect(request).toHaveBeenCalledWith('setSamba', { enabled: false, password: null });
});

test('dismissing the existing-config question keeps everything as it is', async () => {
  request.mockImplementation(answers({ done: false, existing: true }));
  render(<SetupWizard />);

  await screen.findByText('setup.existing.text');
  await userEvent.keyboard('{Escape}');

  await waitFor(() => expect(request).toHaveBeenCalledWith('completeSetup'));
  expect(request).not.toHaveBeenCalledWith('setHostname', expect.anything());
  await waitFor(() => expect(screen.queryByText('setup.title')).not.toBeInTheDocument());
});

test('a fresh install cannot be dismissed by accident', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);

  await screen.findByText('setup.welcome.text');
  await userEvent.keyboard('{Escape}');

  expect(screen.getByText('setup.title')).toBeInTheDocument();
  expect(request).not.toHaveBeenCalledWith('completeSetup');
});

const goToReaderStep = async () => {
  await userEvent.click(await screen.findByText('setup.next'));
  await userEvent.click(screen.getByText('setup.next'));
  await userEvent.click(screen.getByText('setup.next'));
  await screen.findByText('setup.hotspot.text');
  await userEvent.click(screen.getByText('setup.next'));
  await screen.findByText('setup.reader.text');
};

test('choosing an SPI reader enables SPI, installs the software, saves and offers a reboot', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);
  await goToReaderStep();

  await userEvent.click(screen.getByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'RC522 (SPI)' }));
  expect(screen.getByText('settings.rfid.will-enable-spi')).toBeInTheDocument();
  expect(screen.getByText('settings.rfid.will-install')).toBeInTheDocument();
  const ce = screen.getByLabelText('settings.rfid.fields.spi_ce');
  await userEvent.clear(ce);
  await userEvent.type(ce, '1');
  await userEvent.click(screen.getByText('setup.next'));

  await waitFor(() => expect(request).toHaveBeenCalledWith('setReader', {
    module: 'rc522_spi',
    config: { spi_ce: 1, pin_irq: 24 },
  }));
  expect(request).toHaveBeenCalledWith('enableInterface', { name: 'spi' });
  expect(request).toHaveBeenCalledWith('installReaderDependencies', { module: 'rc522_spi' });
  expect(await screen.findByText('setup.finish.reboot')).toBeInTheDocument();
});

test('an out-of-range value blocks the reader step', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);
  await goToReaderStep();

  await userEvent.click(screen.getByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'RC522 (SPI)' }));
  const ce = screen.getByLabelText('settings.rfid.fields.spi_ce');
  await userEvent.clear(ce);
  await userEvent.type(ce, '5');

  expect(screen.getByText('settings.rfid.range')).toBeInTheDocument();
  expect(screen.getByText('setup.next').closest('button')).toBeDisabled();
});

test('a failing reader install shows the error and stays on the step', async () => {
  request.mockImplementation((command) => {
    if (command === 'installReaderDependencies') {
      return Promise.resolve({ error: new Error('no network') });
    }
    return answers({ done: false, existing: false })(command);
  });
  render(<SetupWizard />);
  await goToReaderStep();

  await userEvent.click(screen.getByRole('combobox'));
  await userEvent.click(await screen.findByRole('option', { name: 'RC522 (SPI)' }));
  await userEvent.click(screen.getByText('setup.next'));

  expect(await screen.findByText('no network')).toBeInTheDocument();
  expect(request).not.toHaveBeenCalledWith('setReader', expect.anything());
});

const goToHotspotStep = async () => {
  await userEvent.click(await screen.findByText('setup.next'));
  await userEvent.click(screen.getByText('setup.next'));
  await userEvent.click(screen.getByText('setup.next'));
  await screen.findByText('setup.hotspot.text');
};

test('the hotspot step is optional and changes nothing when left off', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);
  await goToHotspotStep();

  await userEvent.click(screen.getByText('setup.next'));

  await screen.findByText('setup.reader.text');
  expect(request).not.toHaveBeenCalledWith('setHotspot', expect.anything());
});

test('enabling the hotspot needs a valid password, then saves name and password', async () => {
  request.mockImplementation(answers({ done: false, existing: false }));
  render(<SetupWizard />);
  await goToHotspotStep();

  await userEvent.click(screen.getByRole('switch'));
  expect(screen.getByDisplayValue('Phoniebox')).toBeInTheDocument();
  expect(screen.getByText('settings.autohotspot.ip')).toBeInTheDocument();
  expect(screen.getByText('setup.next').closest('button')).toBeDisabled();

  await userEvent.type(screen.getByLabelText('settings.autohotspot.password'), 'short');
  expect(screen.getByText('setup.next').closest('button')).toBeDisabled();

  await userEvent.type(screen.getByLabelText('settings.autohotspot.password'), 'enough');
  await userEvent.click(screen.getByText('setup.next'));

  await screen.findByText('setup.reader.text');
  expect(request).toHaveBeenCalledWith('setHotspot', {
    enabled: true,
    ssid: 'Phoniebox',
    password: 'shortenough',
  });
});

test('a failing hotspot change shows the backend error and stays on the step', async () => {
  request.mockImplementation((command) => (
    command === 'setHotspot'
      ? Promise.resolve({ error: 'The hotspot needs NetworkManager and dnsmasq.' })
      : answers({ done: false, existing: false })(command)
  ));
  render(<SetupWizard />);
  await goToHotspotStep();

  await userEvent.click(screen.getByRole('switch'));
  await userEvent.type(screen.getByLabelText('settings.autohotspot.password'), 'longenough');
  await userEvent.click(screen.getByText('setup.next'));

  expect(await screen.findByText('The hotspot needs NetworkManager and dnsmasq.')).toBeInTheDocument();
  expect(screen.getByText('setup.hotspot.text')).toBeInTheDocument();
});
