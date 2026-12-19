import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../../../utils/request';
import { deleteWebDownloads, downloadWebEpisodes, getWebDownloads } from '../../../../../utils/web-api';
import SongList from './index';

vi.mock('../../../../../utils/request', () => ({ default: vi.fn() }));
vi.mock('../../../../../utils/web-api', () => ({
  cancelWebDownloads: vi.fn(),
  deleteWebDownloads: vi.fn(),
  downloadWebEpisodes: vi.fn(),
  getWebDownloads: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key, options = {}) => `${key.split('.').pop()}${options.count ?? ''}` }),
}));

const episode = (n, extra = {}) => ({
  title: `Episode ${n}`,
  artist: 'Kakadu',
  date: `2026-12-${10 + n}`,
  duration: 600,
  file: `https://cdn/ep${n}.mp3`,
  provider: 'web',
  downloadable: true,
  downloaded: false,
  ...extra,
});

const songs = [episode(1), episode(2), episode(3, { downloaded: true }), episode(4)];

beforeEach(() => {
  vi.clearAllMocks();
  request.mockResolvedValue({ result: songs });
  getWebDownloads.mockResolvedValue({ active: null, queued: 0, completed: 0, failed: [] });
  downloadWebEpisodes.mockResolvedValue({ queued: 2 });
  deleteWebDownloads.mockResolvedValue({ removed: 1, missing: 0 });
});

const renderList = () => render(
  <MemoryRouter initialEntries={['/library/web/podcasts/Kakadu/Kakadu?content_uri=web:podcast:abc']}>
    <Routes>
      <Route element={<SongList />} path="/library/:provider/:view/:artist/:album" />
    </Routes>
  </MemoryRouter>,
);

test('tick several episodes and save them in one batch', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 1');

  expect(screen.queryByRole('button', { name: 'select' })).not.toBeInTheDocument(); // no mode switch needed
  expect(screen.getByRole('button', { name: 'save-selected0' })).toBeDisabled();
  await user.click(screen.getByRole('checkbox', { name: 'Episode 1' }));
  await user.click(screen.getByRole('checkbox', { name: 'Episode 4' }));
  await user.click(screen.getByRole('button', { name: 'save-selected2' }));

  await waitFor(() => expect(downloadWebEpisodes).toHaveBeenCalledWith(
    'web:podcast:abc',
    { urls: ['https://cdn/ep1.mp3', 'https://cdn/ep4.mp3'] },
  ));
  expect(request).not.toHaveBeenCalledWith('play_single', expect.anything());
  expect(screen.getByRole('button', { name: 'save-selected0' })).toBeDisabled(); // ticks cleared
});

test('select all only takes episodes that are not saved yet and follows the search filter', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 1');

  const all = screen.getByRole('checkbox', { name: 'select-all3' }); // 4 episodes, one already saved
  await user.click(all);
  expect(screen.getByRole('button', { name: 'save-selected3' })).toBeEnabled();
  await user.click(screen.getByRole('checkbox', { name: 'select-all3' }));
  expect(screen.getByRole('button', { name: 'save-selected0' })).toBeDisabled();

  await user.type(screen.getByLabelText('search'), 'Episode 4');
  await user.click(screen.getByRole('checkbox', { name: 'select-all1' }));
  await user.click(screen.getByRole('button', { name: 'save-selected1' }));

  await waitFor(() => expect(downloadWebEpisodes).toHaveBeenCalledWith(
    'web:podcast:abc', { urls: ['https://cdn/ep4.mp3'] },
  ));
});

test('already saved episodes cannot be ticked', async () => {
  renderList();
  await screen.findByText('Episode 3');

  const saved = screen.getByRole('checkbox', { name: 'Episode 3' });
  expect(saved).toBeChecked();
  expect(saved).toBeDisabled();
});

test('a saved episode can be deleted after confirming, then the list reloads', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 3');

  await user.click(screen.getByRole('button', { name: 'delete' })); // only Episode 3 is saved
  expect(deleteWebDownloads).not.toHaveBeenCalled(); // asks first
  const dialog = await screen.findByRole('dialog');
  expect(within(dialog).getByText('Episode 3')).toBeInTheDocument();
  request.mockClear();
  await user.click(within(dialog).getByRole('button', { name: 'delete' }));

  await waitFor(() => expect(deleteWebDownloads).toHaveBeenCalledWith(['https://cdn/ep3.mp3']));
  await waitFor(() => expect(request).toHaveBeenCalledWith('songList', expect.anything())); // reloaded
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
});

test('"delete saved" removes every saved copy of the show; cancel keeps them', async () => {
  const user = userEvent.setup();
  request.mockResolvedValue({ result: [episode(1, { downloaded: true }), episode(2), episode(3, { downloaded: true })] });
  renderList();
  await screen.findByText('Episode 1');

  await user.click(screen.getByRole('button', { name: 'delete-saved2' }));
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'cancel' }));
  expect(deleteWebDownloads).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

  await user.click(screen.getByRole('button', { name: 'delete-saved2' }));
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'delete' }));
  await waitFor(() => expect(deleteWebDownloads).toHaveBeenCalledWith(
    ['https://cdn/ep1.mp3', 'https://cdn/ep3.mp3'],
  ));
});

test('a failing delete shows the error and keeps the dialog open', async () => {
  deleteWebDownloads.mockRejectedValue(new Error('Permission denied'));
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 3');

  await user.click(screen.getByRole('button', { name: 'delete' }));
  await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'delete' }));

  expect(await screen.findByText('Permission denied')).toBeInTheDocument();
  expect(screen.getByRole('dialog')).toBeInTheDocument();
});
