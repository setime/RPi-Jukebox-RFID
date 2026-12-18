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

const answers = (setupState, sambaEnabled = false) => (command) => {
  if (command === 'getSetupState') return Promise.resolve({ result: setupState });
  if (command === 'getHostname') return Promise.resolve({ result: 'raspberrypi' });
  if (command === 'getSambaStatus') {
    return Promise.resolve({ result: { installed: true, enabled: sambaEnabled } });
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

  await userEvent.click(await screen.findByText('setup.finish.restart'));
  await waitFor(() => expect(request).toHaveBeenCalledWith('reboot'));
  expect(request).toHaveBeenCalledWith('completeSetup');
});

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
