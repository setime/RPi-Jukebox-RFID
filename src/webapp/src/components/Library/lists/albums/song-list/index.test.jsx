import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../../../utils/request';
import { downloadWebEpisodes, getWebDownloads } from '../../../../../utils/web-api';
import SongList from './index';

vi.mock('../../../../../utils/request', () => ({ default: vi.fn() }));
vi.mock('../../../../../utils/web-api', () => ({
  cancelWebDownloads: vi.fn(),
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
});

const renderList = () => render(
  <MemoryRouter initialEntries={['/library/web/podcasts/Kakadu/Kakadu?content_uri=web:podcast:abc']}>
    <Routes>
      <Route element={<SongList />} path="/library/:provider/:view/:artist/:album" />
    </Routes>
  </MemoryRouter>,
);

test('select several episodes and save them in one batch', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 1');

  await user.click(screen.getByRole('button', { name: 'select' }));
  await user.click(screen.getByText('Episode 1'));
  await user.click(screen.getByText('Episode 4'));
  expect(screen.getByRole('button', { name: 'save-selected2' })).toBeEnabled();
  await user.click(screen.getByRole('button', { name: 'save-selected2' }));

  await waitFor(() => expect(downloadWebEpisodes).toHaveBeenCalledWith(
    'web:podcast:abc',
    { urls: ['https://cdn/ep1.mp3', 'https://cdn/ep4.mp3'] },
  ));
  expect(request).not.toHaveBeenCalledWith('play_single', expect.anything());
  expect(screen.queryByRole('button', { name: 'save-selected2' })).not.toBeInTheDocument(); // batch mode closed
});

test('select all only takes episodes that are not saved yet and follows the search filter', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 1');

  await user.click(screen.getByRole('button', { name: 'select' }));
  await user.click(screen.getByRole('button', { name: 'select-all3' })); // 4 episodes, one already saved
  expect(screen.getByRole('button', { name: 'save-selected3' })).toBeEnabled();
  await user.click(screen.getByRole('button', { name: 'select-none' }));
  expect(screen.getByRole('button', { name: 'save-selected0' })).toBeDisabled();

  await user.type(screen.getByLabelText('search'), 'Episode 4');
  await user.click(screen.getByRole('button', { name: 'select-all1' }));
  await user.click(screen.getByRole('button', { name: 'save-selected1' }));

  await waitFor(() => expect(downloadWebEpisodes).toHaveBeenCalledWith(
    'web:podcast:abc', { urls: ['https://cdn/ep4.mp3'] },
  ));
});

test('leaving batch mode forgets the ticks', async () => {
  const user = userEvent.setup();
  renderList();
  await screen.findByText('Episode 1');

  await user.click(screen.getByRole('button', { name: 'select' }));
  await user.click(screen.getByText('Episode 2'));
  await user.click(screen.getByRole('button', { name: 'done' }));
  await user.click(screen.getByRole('button', { name: 'select' }));

  const row = screen.getByText('Episode 2').closest('li');
  expect(within(row).getByRole('checkbox')).not.toBeChecked();
});
