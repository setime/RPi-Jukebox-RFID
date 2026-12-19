import request from './request';

// The socket rejects with plain strings like "WebError: Could not load ..."
const messageOf = (error) => {
  const text = typeof error === 'string' ? error : error?.message || '';
  return text.replace(/^\w*Error: /, '');
};

const call = async (command, kwargs) => {
  const { result, error } = await request(command, kwargs);
  if (error) throw new Error(messageOf(error) || 'Request failed.');
  return result;
};

const getWebSuggestions = () => call('webSuggestions');

const addWebSource = ({ url, kind, name }) => call('webAddSource', {
  url,
  kind: kind || undefined,
  name: name || undefined,
});

const removeWebSources = (contentUris) => call('webRemoveSources', {
  content_uris: contentUris,
});

const downloadWebEpisodes = (contentUri, { urls, latest } = {}) => call('webDownload', {
  content_uri: contentUri,
  urls,
  latest,
});

const deleteWebDownloads = (urls) => call('webDeleteDownloads', { urls });

const getWebDownloads = () => call('webGetDownloads');

const cancelWebDownloads = () => call('webCancelDownloads');

export {
  addWebSource,
  cancelWebDownloads,
  deleteWebDownloads,
  downloadWebEpisodes,
  getWebDownloads,
  getWebSuggestions,
  messageOf,
  removeWebSources,
};
