import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../../../../utils/request';
import SongListItem from './song-list-item';

vi.mock('../../../../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key.split('.').pop() }),
}));

beforeEach(() => vi.clearAllMocks());

const song = {
  title: 'Wolle',
  artist: 'Ohrenbär',
  date: '2026-12-19',
  duration: 3723,
  file: 'https://cdn/ep.mp3',
  provider: 'web',
};

test('plays the episode through the web provider and shows date, show and length', async () => {
  const user = userEvent.setup();
  render(<SongListItem song={song} />);

  expect(screen.getByText('2026-12-19 • Ohrenbär • 1:02:03')).toBeInTheDocument();
  await user.click(screen.getByText('Wolle'));

  expect(request).toHaveBeenCalledWith('play_single', { song_url: 'https://cdn/ep.mp3', provider: 'web' });
});

test('episodes can be saved offline, saved ones show a check instead', async () => {
  const onDownload = vi.fn();
  const user = userEvent.setup();
  const { rerender } = render(<SongListItem onDownload={onDownload} song={song} />);

  await user.click(screen.getByRole('button', { name: 'save' }));
  expect(onDownload).toHaveBeenCalled();
  expect(request).not.toHaveBeenCalled(); // saving must not start playback

  rerender(<SongListItem onDownload={onDownload} song={{ ...song, downloaded: true }} />);
  expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
  expect(screen.getByLabelText('saved')).toBeInTheDocument();
});

test('lists without a save handler (streams, local music) show no save button', () => {
  render(<SongListItem song={{ ...song, duration: 0 }} />);

  expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
  expect(screen.getByText('2026-12-19 • Ohrenbär')).toBeInTheDocument();
});

test('picking an episode for a card registers it instead of playing', async () => {
  const registerMusicToCard = vi.fn();
  const user = userEvent.setup();
  render(<SongListItem isSelecting registerMusicToCard={registerMusicToCard} song={song} />);

  await user.click(screen.getByText('Wolle'));

  expect(registerMusicToCard).toHaveBeenCalledWith('play_single', { song_url: 'https://cdn/ep.mp3', provider: 'web' });
  expect(request).not.toHaveBeenCalled();
});

test('in batch mode a click ticks the episode instead of playing it', async () => {
  const onToggleSelected = vi.fn();
  const user = userEvent.setup();
  const { rerender } = render(
    <SongListItem batchMode onDownload={vi.fn()} onToggleSelected={onToggleSelected} song={song} />,
  );

  expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
  expect(screen.getByRole('checkbox', { name: 'Wolle' })).not.toBeChecked();
  await user.click(screen.getByText('Wolle'));
  expect(onToggleSelected).toHaveBeenCalledTimes(1);
  expect(request).not.toHaveBeenCalled();

  rerender(<SongListItem batchMode onToggleSelected={onToggleSelected} selected song={song} />);
  expect(screen.getByRole('checkbox', { name: 'Wolle' })).toBeChecked();
});

test('episodes that are already saved cannot be ticked', async () => {
  const onToggleSelected = vi.fn();
  const user = userEvent.setup();
  render(<SongListItem batchMode onToggleSelected={onToggleSelected} song={{ ...song, downloaded: true }} />);

  expect(screen.getByRole('checkbox', { name: 'Wolle' })).toBeChecked();
  const row = screen.getByText('Wolle').closest('[role="button"], div.MuiListItemButton-root');
  expect(row).toHaveAttribute('aria-disabled', 'true');
  await expect(user.click(row)).rejects.toThrow(/pointer-events/);
  expect(onToggleSelected).not.toHaveBeenCalled();
});
