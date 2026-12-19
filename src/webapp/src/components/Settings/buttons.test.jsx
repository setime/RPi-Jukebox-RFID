import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, test, vi } from 'vitest';

import request from '../../utils/request';
import SettingsButtons from './buttons';

vi.mock('../../utils/request', () => ({ default: vi.fn() }));
vi.mock('react-i18next', () => {
  const t = (key, options) => (options ? `${key} ${JSON.stringify(options)}` : key);
  return { useTranslation: () => ({ t }) };
});

const FUNCTIONS = ['toggle', 'next_song', 'prev_song', 'volume_up', 'volume_down'];

const config = (overrides = {}) => ({
  enabled: true,
  running: true,
  functions: FUNCTIONS,
  blocked: { 6: 'rfid-irq', 9: 'rfid-spi' },
  buttons: [
    { name: 'VolumeUp', type: 'Button', function: 'volume_up', editable: true, pin: 22, pins: [22] },
    { name: 'NextSong', type: 'Button', function: 'next_song', editable: true, pin: 18, pins: [18] },
    ...(overrides.extra || []),
  ],
  ...overrides,
});

const later = (value, ms = 10) => new Promise(resolve => setTimeout(() => resolve(value), ms));

const answers = (cfg, extra = {}) => (command, kwargs) => {
  if (command === 'getButtonConfig') return Promise.resolve({ result: cfg });
  if (extra[command]) return extra[command](kwargs);
  return Promise.resolve({ result: {} });
};

const rowsOf = () => screen.getAllByTestId('button-row');
const button = name => screen.getByText(name).closest('button');

beforeEach(() => {
  request.mockReset();
});

test('lists the saved buttons with their function and pin', async () => {
  request.mockImplementation(answers(config()));
  render(<SettingsButtons />);

  await screen.findAllByTestId('button-row');
  expect(rowsOf()).toHaveLength(2);
  expect(within(rowsOf()[0]).getByText('settings.buttons.functions.volume_up')).toBeInTheDocument();
  expect(within(rowsOf()[0]).getByText(/"gpio":22,/)).toBeInTheDocument();
  expect(button('settings.buttons.apply')).toBeDisabled();
});

test('shows the real backend error when loading fails', async () => {
  request.mockResolvedValue({ error: 'Method not found' });
  render(<SettingsButtons />);

  expect(await screen.findByText('Method not found')).toBeInTheDocument();
});

test('inputs the app cannot edit are listed and left alone', async () => {
  const extra = [{ name: 'Rotary', type: 'RotaryEncoder', function: null, editable: false, pin: null, pins: [5, 6] }];
  request.mockImplementation(answers(config({ extra })));
  render(<SettingsButtons />);

  expect(await screen.findByText(/settings.buttons.custom-text.*Rotary/)).toBeInTheDocument();
  expect(rowsOf()).toHaveLength(2);
});

test('adding a button picks a free pin and saving sends only function and pin', async () => {
  const onSave = vi.fn(() => Promise.resolve({ result: { restart_required: true } }));
  request.mockImplementation(answers(config(), { setButtonConfig: onSave }));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(screen.getByText('settings.buttons.add'));
  expect(rowsOf()).toHaveLength(3);
  await userEvent.click(button('settings.buttons.apply'));

  await waitFor(() => expect(onSave).toHaveBeenCalled());
  const sent = onSave.mock.calls[0][0].buttons_config;
  expect(sent.slice(0, 2)).toEqual([{ function: 'volume_up', pin: 22 }, { function: 'next_song', pin: 18 }]);
  expect(sent[2]).toEqual({ function: 'toggle', pin: 2 });
  expect(await screen.findByText('settings.buttons.saved')).toBeInTheDocument();
  expect(screen.getByText('settings.buttons.restart-now')).toBeInTheDocument();
});

test('a pin used by the RFID reader cannot be chosen', async () => {
  request.mockImplementation(answers(config()));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(within(rowsOf()[0]).getByLabelText('settings.buttons.pin'));

  const blocked = await screen.findByRole('option', { name: /"gpio":6,/ });
  expect(blocked).toHaveAttribute('aria-disabled', 'true');
  expect(screen.getByRole('option', { name: /"gpio":5,/ })).not.toHaveAttribute('aria-disabled', 'true');
});

test('two buttons on the same pin block saving', async () => {
  request.mockImplementation(answers(config()));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(within(rowsOf()[1]).getByLabelText('settings.buttons.pin'));
  await userEvent.click(await screen.findByRole('option', { name: /"gpio":22,/ }));

  expect(screen.getAllByText('settings.buttons.pin-twice').length).toBeGreaterThan(0);
  expect(button('settings.buttons.apply')).toBeDisabled();
});

test('removing a button can be saved', async () => {
  const onSave = vi.fn(() => Promise.resolve({ result: {} }));
  request.mockImplementation(answers(config(), { setButtonConfig: onSave }));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(within(rowsOf()[0]).getByLabelText('settings.buttons.remove'));
  await userEvent.click(button('settings.buttons.apply'));

  await waitFor(() => expect(onSave).toHaveBeenCalledWith({
    buttons_config: [{ function: 'next_song', pin: 18 }],
  }));
});

test('a rejected save shows the backend message and keeps the edits', async () => {
  const onSave = vi.fn(() => Promise.resolve({ error: 'GPIO 6 is already used by rfid-irq.' }));
  request.mockImplementation(answers(config(), { setButtonConfig: onSave }));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(screen.getByText('settings.buttons.add'));
  await userEvent.click(button('settings.buttons.apply'));

  expect(await screen.findByText('GPIO 6 is already used by rfid-irq.')).toBeInTheDocument();
  expect(rowsOf()).toHaveLength(3);
});

test('testing needs saved buttons and a restart after changes', async () => {
  request.mockImplementation(answers(config()));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  expect(button('settings.buttons.test')).toBeEnabled();
  await userEvent.click(screen.getByText('settings.buttons.add'));

  expect(button('settings.buttons.test')).toBeDisabled();
  expect(screen.getByText('settings.buttons.test-save-first')).toBeInTheDocument();
});

test('testing is not offered until the Jukebox runs with the saved buttons', async () => {
  request.mockImplementation(answers(config({ running: false })));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  expect(button('settings.buttons.test')).toBeDisabled();
  expect(screen.getByText('settings.buttons.test-restart-first')).toBeInTheDocument();
});

test('the test marks each button as it is pressed and never runs actions', async () => {
  let pressed = {};
  const onStates = vi.fn(() => later({
    result: {
      running: true,
      buttons: [{ name: 'VolumeUp', pin: 22, pressed: Boolean(pressed[22]) },
        { name: 'NextSong', pin: 18, pressed: Boolean(pressed[18]) }],
    },
  }));
  request.mockImplementation(answers(config(), { getButtonStates: onStates }));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(button('settings.buttons.test'));
  expect(await screen.findAllByText('settings.buttons.waiting')).toHaveLength(2);
  expect(onStates).toHaveBeenCalledWith({ window: 0.2 });

  pressed = { 22: true };
  expect(await within(rowsOf()[0]).findByText('settings.buttons.pressed')).toBeInTheDocument();
  pressed = {};
  // Released again: the button stays marked as working, the other one still waits
  expect(await within(rowsOf()[0]).findByText('settings.buttons.works')).toBeInTheDocument();
  expect(within(rowsOf()[1]).getByText('settings.buttons.waiting')).toBeInTheDocument();
  expect(screen.getByText(/settings.buttons.testing.*"done":1.*"total":2/)).toBeInTheDocument();

  await userEvent.click(button('settings.buttons.stop-test'));
  expect(screen.queryByText('settings.buttons.works')).not.toBeInTheDocument();
  expect(request.mock.calls.map(call => call[0])).not.toContain('setButtonConfig');
});

test('a failing test shows the error and stops', async () => {
  const onStates = vi.fn(() => later({ error: 'Backend gone' }));
  request.mockImplementation(answers(config(), { getButtonStates: onStates }));
  render(<SettingsButtons />);
  await screen.findAllByTestId('button-row');

  await userEvent.click(button('settings.buttons.test'));

  expect(await screen.findByText('Backend gone')).toBeInTheDocument();
  expect(button('settings.buttons.test')).toBeEnabled();
});
