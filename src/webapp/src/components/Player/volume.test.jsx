import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';

import PubSubContext from '../../context/pubsub/context';
import request from '../../utils/request';
import Volume, { VOLUME_MAX_ATTEMPTS, VOLUME_RETRY_MS } from './volume';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = key => key; // stable identity, like the real i18next `t`
  return { useTranslation: () => ({ t }) };
});

const renderVolume = (state = {}) => render(
  <PubSubContext.Provider value={{ state, setState: vi.fn() }}>
    <Volume />
  </PubSubContext.Provider>,
);

const answers = ({ volume, max }) => (command) => {
  if (command === 'getVolume') return Promise.resolve(volume);
  if (command === 'getMaxVolume') return Promise.resolve(max);
  return Promise.resolve({ result: undefined });
};
const ok = (result) => ({ result });
const failed = () => ({ error: new Error('backend not ready') });

const slider = () => screen.getByRole('slider');

beforeEach(() => {
  request.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

test('shows the volume and limit reported by the backend and can be moved', async () => {
  request.mockImplementation(answers({ volume: ok(40), max: ok(70) }));
  renderVolume();

  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '40'));
  slider().focus();
  await userEvent.keyboard('{ArrowRight}');

  await waitFor(() => expect(request).toHaveBeenCalledWith('setVolume', { volume: 41 }));
});

test('the slider cannot go above the maximum volume', async () => {
  request.mockImplementation(answers({ volume: ok(70), max: ok(70) }));
  renderVolume();

  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '70'));
  slider().focus();
  await userEvent.keyboard('{ArrowRight}');

  expect(slider()).toHaveAttribute('aria-valuenow', '70');
});

test('keeps asking until the backend is ready instead of staying at 0 and locked', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let backendReady = false;
  request.mockImplementation((command) => {
    if (!backendReady) return Promise.resolve(failed());
    return answers({ volume: ok(40), max: ok(70) })(command);
  });
  renderVolume();

  await act(async () => { await vi.advanceTimersByTimeAsync(VOLUME_RETRY_MS); });
  expect(slider()).toHaveAttribute('aria-valuenow', '0');

  backendReady = true;
  await act(async () => { await vi.advanceTimersByTimeAsync(VOLUME_RETRY_MS); });

  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '40'));
  // Once it knows the limit, moving works.
  slider().focus();
  await userEvent.keyboard('{ArrowRight}');
  await waitFor(() => expect(request).toHaveBeenCalledWith('setVolume', { volume: 41 }));
});

test('a failed limit lookup does not lock the slider', async () => {
  request.mockImplementation(answers({ volume: ok(40), max: failed() }));
  renderVolume();

  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '40'));
  slider().focus();
  await userEvent.keyboard('{ArrowRight}');

  await waitFor(() => expect(request).toHaveBeenCalledWith('setVolume', { volume: 41 }));
});

test('ignores empty or non-numeric answers', async () => {
  request.mockImplementation(answers({ volume: ok(null), max: ok('x') }));
  renderVolume();

  await waitFor(() => expect(request).toHaveBeenCalledWith('getVolume'));
  expect(slider()).toHaveAttribute('aria-valuenow', '0');
});

test('stops retrying after a bounded number of attempts', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  request.mockImplementation(() => Promise.resolve(failed()));
  renderVolume();

  await act(async () => {
    await vi.advanceTimersByTimeAsync(VOLUME_RETRY_MS * (VOLUME_MAX_ATTEMPTS + 5));
  });

  const volumeCalls = request.mock.calls.filter(([command]) => command === 'getVolume').length;
  expect(volumeCalls).toBe(VOLUME_MAX_ATTEMPTS);
});

test('pushed volume updates from the backend move the slider', async () => {
  request.mockImplementation(answers({ volume: ok(40), max: ok(70) }));
  renderVolume({ 'volume.level': { volume: 55, mute: 0 } });

  await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '55'));
});
