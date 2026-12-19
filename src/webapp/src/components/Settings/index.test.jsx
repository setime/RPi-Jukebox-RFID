import { render, screen } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';

vi.mock('react-i18next', () => {
  const t = key => key;
  return { useTranslation: () => ({ t }) };
});
vi.mock('./status/index', () => ({ default: () => <div>status</div> }));
vi.mock('./audio/index', () => ({ default: () => <div>audio</div> }));
vi.mock('./general', () => ({ default: () => <div>general</div> }));
vi.mock('./timers/index', () => ({ default: () => <div>timers</div> }));
vi.mock('./rfid', () => ({ default: () => <div>rfid</div> }));
vi.mock('./secondswipe', () => ({ default: () => <div>secondswipe</div> }));
vi.mock('./network', () => ({ default: () => <div>network</div> }));
vi.mock('./autohotspot', () => ({ default: () => <div>hotspot</div> }));
vi.mock('./samba', () => ({ default: () => <div>samba</div> }));
vi.mock('./spotify', () => ({ default: () => <div>spotify</div> }));
vi.mock('./backup', () => ({ default: () => <div>backup</div> }));
vi.mock('./buttons', () => ({ default: () => <div>buttons</div> }));
vi.mock('./systemcontrols', () => ({ default: () => <div>systemcontrols</div> }));

import Settings from './index';

const Location = () => {
  const { pathname, search } = useLocation();
  return <div data-testid="location">{pathname + search}</div>;
};

const renderAt = (entry = '/settings') => render(
  <MemoryRouter initialEntries={[entry]}>
    <Settings />
    <Location />
  </MemoryRouter>,
);

test('shows the first group by default, with status always visible', () => {
  renderAt();
  expect(screen.getByText('status')).toBeInTheDocument();
  expect(screen.getByText('audio')).toBeInTheDocument();
  expect(screen.queryByText('backup')).toBeNull();
});

test('switching tab shows that group and keeps it in the route, not a bare hash', async () => {
  renderAt();
  await userEvent.click(screen.getByRole('tab', { name: 'settings.groups.system' }));
  expect(screen.getByText('backup')).toBeInTheDocument();
  expect(screen.queryByText('audio')).toBeNull();
  expect(screen.getByTestId('location')).toHaveTextContent('/settings?tab=system');
  expect(window.location.hash).toBe('');
});

test('has exactly four groups, with Spotify under playback and backup under system', async () => {
  renderAt();
  expect(screen.getAllByRole('tab')).toHaveLength(4);
  expect(screen.getByText('spotify')).toBeInTheDocument();
  expect(screen.queryByText('backup')).toBeNull();
  await userEvent.click(screen.getByRole('tab', { name: 'settings.groups.system' }));
  expect(screen.getByText('backup')).toBeInTheDocument();
  expect(screen.getByText('systemcontrols')).toBeInTheDocument();
});

test('opens the group named in the route', () => {
  renderAt('/settings?tab=network');
  expect(screen.getByText('samba')).toBeInTheDocument();
});

test('an unknown group falls back to the first one', () => {
  renderAt('/settings?tab=bogus');
  expect(screen.getByText('audio')).toBeInTheDocument();
});
