import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import {
  createLibraryFolder,
  refreshLibrary,
  uploadLibraryFile,
} from '../../../../utils/library-api';
import AddStreamDialog from './add-stream-dialog';

vi.mock('../../../../utils/library-api', () => ({
  createLibraryFolder: vi.fn(),
  refreshLibrary: vi.fn(),
  translateLibraryError: (t, error) => error.message,
  uploadLibraryFile: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key.split('.').pop() }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  createLibraryFolder.mockResolvedValue({});
  uploadLibraryFile.mockResolvedValue({});
  refreshLibrary.mockResolvedValue({});
});

const renderDialog = (props = {}) => render(
  <AddStreamDialog folder="." onClose={vi.fn()} onCreated={vi.fn()} open {...props} />,
);

test('creates a folder with a podcast.txt containing the URL', async () => {
  const onCreated = vi.fn();
  const user = userEvent.setup();
  renderDialog({ onCreated });

  await user.type(screen.getByLabelText(/^name/), 'Kakadu');
  await user.type(screen.getByLabelText(/^urls/), 'https://example.org/feed.rss');
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  await waitFor(() => expect(onCreated).toHaveBeenCalled());
  expect(createLibraryFolder).toHaveBeenCalledWith('.', 'Kakadu');
  const upload = uploadLibraryFile.mock.calls[0][0];
  expect(upload.folder).toBe('Kakadu');
  expect(upload.file.name).toBe('podcast.txt');
  expect(await upload.file.text()).toBe('https://example.org/feed.rss\n');
  expect(refreshLibrary).toHaveBeenCalled();
});

test('uses livestream.txt for livestreams and rejects invalid URLs', async () => {
  const user = userEvent.setup();
  renderDialog({ folder: 'Radio' });

  await user.click(screen.getByRole('button', { name: 'livestream' }));
  await user.type(screen.getByLabelText(/^name/), 'WDR');
  await user.type(screen.getByLabelText(/^urls/), 'not a url');
  expect(screen.getByRole('button', { name: 'confirm' })).toBeDisabled();

  await user.clear(screen.getByLabelText(/^urls/));
  await user.type(screen.getByLabelText(/^urls/), 'https://example.org/stream.mp3');
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  await waitFor(() => expect(uploadLibraryFile).toHaveBeenCalled());
  const upload = uploadLibraryFile.mock.calls[0][0];
  expect(upload.folder).toBe('Radio/WDR');
  expect(upload.file.name).toBe('livestream.txt');
});

test('podcast suggestions fill in name and feed URL and are hidden for livestreams', async () => {
  const user = userEvent.setup();
  renderDialog();

  await user.click(screen.getByRole('button', { name: 'Kakadu' }));

  expect(screen.getByLabelText(/^name/)).toHaveValue('Kakadu');
  expect(screen.getByLabelText(/^urls/)).toHaveValue('https://www.kakadu.de/kakadu-104.xml');
  expect(screen.getByRole('button', { name: 'confirm' })).toBeEnabled();

  await user.click(screen.getByRole('button', { name: 'livestream' }));
  expect(screen.queryByRole('button', { name: 'Kakadu' })).not.toBeInTheDocument();
});

test('a suggestion can be saved as a podcast card folder', async () => {
  const onCreated = vi.fn();
  const user = userEvent.setup();
  renderDialog({ onCreated });

  await user.click(screen.getByRole('button', { name: 'Ohrenbär' }));
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  await waitFor(() => expect(onCreated).toHaveBeenCalled());
  expect(createLibraryFolder).toHaveBeenCalledWith('.', 'Ohrenbär');
  const upload = uploadLibraryFile.mock.calls[0][0];
  expect(upload.file.name).toBe('podcast.txt');
  expect(await upload.file.text()).toContain('ohrenbaer.de/podcast');
});
