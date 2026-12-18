import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import BackupPanel, { backupLabel } from './index';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = key => key;
  return { useTranslation: () => ({ t }) };
});

const status = {
  url: 'https://cloud/dav/', username: 'me', password_set: true, directory: 'Phoniebox',
  verify_tls: true, enabled: false, interval_hours: 24, interval_choices: [6, 12, 24, 168],
  keep: 10, last_success: 0, last_error: '', next_due: 0,
};

beforeEach(() => request.mockReset());

const answer = (overrides = {}) => request.mockImplementation(async (command) => {
  if (command in overrides) return overrides[command];
  if (command === 'getBackupStatus') return { result: status };
  if (command === 'setBackupSettings') return { result: status };
  return { result: 'ok' };
});

test('connect saves settings and keeps the stored password when none is typed', async () => {
  answer();
  render(<BackupPanel />);
  const connect = await screen.findByText('settings.backup.connect');
  await waitFor(() => expect(connect.closest('button')).toBeEnabled());
  await userEvent.click(connect);

  await waitFor(() => expect(request).toHaveBeenCalledWith('testBackupConnection', undefined));
  expect(request).toHaveBeenCalledWith('setBackupSettings', expect.objectContaining({
    url: 'https://cloud/dav/', username: 'me', password: null,
  }));
});

test('restore asks for confirmation, then restores the chosen backup', async () => {
  answer({
    listBackups: { result: [
      { name: 'phoniebox-Jukebox-20261218T100000Z.tar.gz', size: 1, modified: '' },
      { name: 'phoniebox-Jukebox-20261217T100000Z.tar.gz', size: 1, modified: '' },
    ] },
  });
  const onRestored = vi.fn();
  render(<BackupPanel onRestored={onRestored} />);

  const show = await screen.findByText('settings.backup.show-backups');
  await waitFor(() => expect(show.closest('button')).toBeEnabled());
  await userEvent.click(show);
  await userEvent.click(await screen.findByText('settings.backup.restore'));
  expect(request).not.toHaveBeenCalledWith('restoreBackup', expect.anything());

  const dialog = await screen.findByRole('dialog');
  await userEvent.click(within(dialog).getByText('settings.backup.restore'));
  await waitFor(() => expect(request).toHaveBeenCalledWith('restoreBackup', {
    name: 'phoniebox-Jukebox-20261218T100000Z.tar.gz', restart: true,
  }));
  await waitFor(() => expect(onRestored).toHaveBeenCalled());
});

test('wizard mode hides the schedule', async () => {
  answer();
  render(<BackupPanel showSchedule={false} />);
  await screen.findByText('settings.backup.connect');
  expect(screen.queryByText('settings.backup.backup-now')).toBeNull();
});

test('backupLabel falls back to the file name', () => {
  expect(backupLabel({ name: 'phoniebox-x.tar.gz' })).toBe('phoniebox-x.tar.gz');
});

test('shows the server error text when the request is rejected with a string', async () => {
  answer({ testBackupConnection: { error: 'Cannot reach server: no DNS' } });
  render(<BackupPanel />);
  const connect = await screen.findByText('settings.backup.connect');
  await waitFor(() => expect(connect.closest('button')).toBeEnabled());
  await userEvent.click(connect);
  expect(await screen.findByText('Cannot reach server: no DNS')).toBeInTheDocument();
  expect(screen.getByText('settings.backup.connect-failed')).toBeInTheDocument();
});
