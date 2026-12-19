import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import { getWebSuggestions } from '../../../../utils/web-api';
import AddWebSourceDialog from './add-source-dialog';

vi.mock('../../../../utils/web-api', () => ({ getWebSuggestions: vi.fn() }));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key) => key.split('.').pop() }),
}));

beforeEach(() => {
  vi.clearAllMocks();
  getWebSuggestions.mockResolvedValue([
    { kind: 'podcast', name: 'Kakadu', url: 'https://www.kakadu.de/kakadu-104.xml' },
  ]);
});

const renderDialog = (props = {}) => render(
  <AddWebSourceDialog onAdd={vi.fn()} onClose={vi.fn()} open {...props} />,
);

test('a suggestion fills in address, name and type', async () => {
  const onAdd = vi.fn().mockResolvedValue();
  const user = userEvent.setup();
  renderDialog({ onAdd });

  await user.click(await screen.findByRole('button', { name: 'Kakadu' }));
  expect(screen.getByLabelText(/^url$/)).toHaveValue('https://www.kakadu.de/kakadu-104.xml');
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  await waitFor(() => expect(onAdd).toHaveBeenCalledWith({
    url: 'https://www.kakadu.de/kakadu-104.xml',
    kind: 'podcast',
    name: 'Kakadu',
  }));
});

test('only valid http(s) addresses can be added, type defaults to detection', async () => {
  const onAdd = vi.fn().mockResolvedValue();
  const user = userEvent.setup();
  renderDialog({ onAdd });

  await user.type(screen.getByLabelText(/^url$/), 'not a url');
  expect(screen.getByRole('button', { name: 'confirm' })).toBeDisabled();

  await user.clear(screen.getByLabelText(/^url$/));
  await user.type(screen.getByLabelText(/^url$/), 'https://radio.example/live.mp3');
  await user.click(screen.getByRole('button', { name: 'stream' }));
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  await waitFor(() => expect(onAdd).toHaveBeenCalledWith({
    url: 'https://radio.example/live.mp3',
    kind: 'stream',
    name: '',
  }));
});

test('shows the error of a failed add and stays open for another try', async () => {
  const onAdd = vi.fn().mockRejectedValue(new Error('This address is not a podcast feed (RSS).'));
  const user = userEvent.setup();
  renderDialog({ onAdd });

  await user.type(screen.getByLabelText(/^url$/), 'https://x.example/page');
  await user.click(screen.getByRole('button', { name: 'confirm' }));

  expect(await screen.findByText('This address is not a podcast feed (RSS).')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'confirm' })).toBeEnabled();
});
