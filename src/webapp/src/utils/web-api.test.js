import { beforeEach, expect, test, vi } from 'vitest';

import request from './request';
import {
  addWebSource,
  deleteWebDownloads,
  downloadWebEpisodes,
  getWebDownloads,
  messageOf,
  removeWebSources,
} from './web-api';

vi.mock('./request', () => ({ default: vi.fn() }));

beforeEach(() => vi.clearAllMocks());

test('messageOf strips the python exception class from socket errors', () => {
  expect(messageOf('WebError: Could not load. Is it online?')).toBe('Could not load. Is it online?');
  expect(messageOf(new Error('boom'))).toBe('boom');
  expect(messageOf(undefined)).toBe('');
});

test('addWebSource sends only the given fields and returns the item', async () => {
  request.mockResolvedValue({ result: { album: 'Kakadu' } });

  const item = await addWebSource({ url: 'https://x/feed.xml', kind: '', name: '' });

  expect(item).toEqual({ album: 'Kakadu' });
  expect(request).toHaveBeenCalledWith('webAddSource', {
    url: 'https://x/feed.xml',
    kind: undefined,
    name: undefined,
  });
});

test('failed requests reject with a readable message', async () => {
  request.mockResolvedValue({ error: 'WebError: This address is not a podcast feed (RSS).' });

  await expect(addWebSource({ url: 'https://x' })).rejects.toThrow('This address is not a podcast feed (RSS).');
});

test('remove, download and status use the matching commands', async () => {
  request.mockResolvedValue({ result: { queued: 1 } });

  await removeWebSources(['web:podcast:a']);
  await downloadWebEpisodes('web:podcast:a', { latest: 5 });
  await getWebDownloads();
  await deleteWebDownloads(['https://cdn/ep.mp3']);

  expect(request).toHaveBeenNthCalledWith(1, 'webRemoveSources', { content_uris: ['web:podcast:a'] });
  expect(request).toHaveBeenNthCalledWith(2, 'webDownload', {
    content_uri: 'web:podcast:a',
    urls: undefined,
    latest: 5,
  });
  expect(request).toHaveBeenNthCalledWith(3, 'webGetDownloads', undefined);
  expect(request).toHaveBeenNthCalledWith(4, 'webDeleteDownloads', { urls: ['https://cdn/ep.mp3'] });
});
