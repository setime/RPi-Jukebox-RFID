import { act, render, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import {
  cancelWebDownloads,
  downloadWebEpisodes,
  getWebDownloads,
} from '../../../../../utils/web-api';
import WebEpisodeTools, { useWebDownloads } from './web-tools';

vi.mock('../../../../../utils/web-api', () => ({
  cancelWebDownloads: vi.fn(),
  downloadWebEpisodes: vi.fn(),
  getWebDownloads: vi.fn(),
}));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key, options = {}) => `${key.split('.').pop()}${options.count ?? ''}` }),
}));

const idle = { active: null, queued: 0, completed: 0, failed: [] };

beforeEach(() => {
  vi.clearAllMocks();
  getWebDownloads.mockResolvedValue(idle);
  downloadWebEpisodes.mockResolvedValue({ queued: 1 });
});

const renderTools = (downloads = {}, props = {}) => {
  const value = { cancel: vi.fn(), error: '', pending: new Set(), start: vi.fn(), status: idle, ...downloads };
  render(
    <WebEpisodeTools
      disabled={false}
      downloads={value}
      filter=""
      onFilterChange={vi.fn()}
      songCount={12}
      {...props}
    />,
  );
  return value;
};

test('offers to save the latest episodes or all of them', async () => {
  const user = userEvent.setup();
  const downloads = renderTools();

  await user.click(screen.getByRole('button', { name: 'save-latest5' }));
  await user.click(screen.getByRole('button', { name: 'save-all12' }));

  expect(downloads.start).toHaveBeenNthCalledWith(1, { latest: 5 });
  expect(downloads.start).toHaveBeenNthCalledWith(2, {});
});

test('typing in the search field reports the filter', async () => {
  const onFilterChange = vi.fn();
  const user = userEvent.setup();
  renderTools({}, { onFilterChange });

  await user.type(screen.getByLabelText('search'), 'w');

  expect(onFilterChange).toHaveBeenCalledWith('w');
});

test('while saving the buttons are disabled and a progress bar can be cancelled', async () => {
  const user = userEvent.setup();
  const downloads = renderTools({
    status: { active: { title: 'Wolle', done: 50, total: 100 }, queued: 2, completed: 0, failed: [] },
  });

  expect(screen.getByRole('button', { name: 'save-latest5' })).toBeDisabled();
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');
  await user.click(screen.getByRole('button', { name: 'cancel' }));
  expect(downloads.cancel).toHaveBeenCalled();
});

test('failed episodes are reported after the queue is done', () => {
  renderTools({
    status: { active: null, queued: 0, completed: 1, failed: [{ title: 'Alt', error: 'Not enough free disk space.' }] },
  });

  expect(screen.getByRole('alert')).toBeInTheDocument();
});

test('the hook follows a download and tells the list when it is finished', async () => {
  const onFinished = vi.fn();
  const busy = { active: { title: 'Wolle', done: 1, total: 2 }, queued: 0, completed: 0, failed: [] };
  getWebDownloads.mockResolvedValueOnce(idle).mockResolvedValue(idle);

  const { result } = renderHook(() => useWebDownloads('web:podcast:a', onFinished, true));
  await waitFor(() => expect(result.current.status).toEqual(idle));

  getWebDownloads.mockResolvedValueOnce(busy).mockResolvedValue(idle);
  await act(() => result.current.start({ urls: ['https://cdn/ep.mp3'] }, ['https://cdn/ep.mp3']));

  expect(downloadWebEpisodes).toHaveBeenCalledWith('web:podcast:a', { urls: ['https://cdn/ep.mp3'] });
  expect(result.current.pending.has('https://cdn/ep.mp3')).toBe(true);
  await waitFor(() => expect(onFinished).toHaveBeenCalledTimes(1), { timeout: 4000 });
  expect(result.current.pending.size).toBe(0);
});

test('the hook stays quiet when disabled and reports start errors', async () => {
  const { result, rerender } = renderHook(
    ({ enabled }) => useWebDownloads('web:podcast:a', vi.fn(), enabled),
    { initialProps: { enabled: false } },
  );
  expect(getWebDownloads).not.toHaveBeenCalled();

  rerender({ enabled: true });
  downloadWebEpisodes.mockRejectedValue(new Error('Live streams cannot be saved.'));
  await act(() => result.current.start({}));
  expect(result.current.error).toBe('Live streams cannot be saved.');

  await act(() => result.current.cancel());
  expect(cancelWebDownloads).toHaveBeenCalled();
});
