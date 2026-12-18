import pytest

from components.gpio.gpioz.core import buttons
from components.rfid import reader_settings


def device(function_id, pin):
    return buttons.build_device(function_id, pin)


# The configuration the Pi had at the time this feature was written
PI_CONFIG = {
    'VolumeUp': {'type': 'Button', 'kwargs': {'pin': 22, 'hold_time': 0.75, 'hold_repeat': True},
                 'actions': {'on_press': {'alias': 'change_volume', 'args': 5}}},
    'VolumeDown': {'type': 'Button', 'kwargs': {'pin': 27, 'hold_time': 0.75, 'hold_repeat': True},
                   'actions': {'on_press': {'alias': 'change_volume', 'args': -5}}},
    'NextSong': {'type': 'Button', 'kwargs': {'pin': 18}, 'actions': {'on_press': {'alias': 'next_song'}}},
    'PreviousSong': {'type': 'Button', 'kwargs': {'pin': 14}, 'actions': {'on_press': {'alias': 'prev_song'}}},
    'TogglePlayback': {'type': 'Button', 'kwargs': {'pin': 15}, 'actions': {'on_press': {'alias': 'toggle'}}},
}


def test_existing_buttons_are_recognised_with_their_function_and_pin():
    described = {b['name']: b for b in buttons.describe_buttons(PI_CONFIG)}

    assert {name: (b['function'], b['pin'], b['editable']) for name, b in described.items()} == {
        'VolumeUp': ('volume_up', 22, True),
        'VolumeDown': ('volume_down', 27, True),
        'NextSong': ('next_song', 18, True),
        'PreviousSong': ('prev_song', 14, True),
        'TogglePlayback': ('toggle', 15, True),
    }


def test_the_volume_buttons_repeat_while_held():
    assert device('volume_up', 22) == PI_CONFIG['VolumeUp']
    assert device('volume_down', 27) == PI_CONFIG['VolumeDown']


def test_shutdown_needs_a_long_press():
    assert device('shutdown', 3) == {'type': 'LongPressButton', 'kwargs': {'pin': 3, 'hold_time': 3},
                                     'actions': {'on_press': {'alias': 'shutdown'}}}
    assert buttons.function_of(device('shutdown', 3)) == 'shutdown'
    # A plain button with the shutdown alias would shut down on every tap, so it is not offered
    plain = {'type': 'Button', 'kwargs': {'pin': 3}, 'actions': {'on_press': {'alias': 'shutdown'}}}
    assert buttons.function_of(plain) is None


@pytest.mark.parametrize('config', [
    {'type': 'RotaryEncoder', 'kwargs': {'a': 5, 'b': 6},
     'actions': {'on_rotate_clockwise': {'alias': 'change_volume', 'args': 5}}},
    {'type': 'ShortLongPressButton', 'kwargs': {'pin': 8, 'hold_time': 1},
     'actions': {'on_short_press': {'alias': 'prev_song'}, 'on_long_press': {'alias': 'next_song'}}},
    {'type': 'Button', 'kwargs': {'pin': 5, 'bounce_time': 0.1}, 'actions': {'on_press': {'alias': 'toggle'}}},
    {'type': 'Button', 'kwargs': {'pin': 5}, 'actions': {'on_press': {'alias': 'play_card'}}},
    {'type': 'Button', 'kwargs': {'pin': 5}, 'actions': {'on_press': {'alias': 'change_volume', 'args': 3}}},
    {'type': 'Button', 'kwargs': {'pin': 5}, 'actions': {}},
    {'type': 'Button', 'kwargs': {}, 'actions': {'on_press': {'alias': 'toggle'}}},
])
def test_devices_the_web_app_cannot_represent_are_read_only(config):
    assert buttons.function_of(config) is None
    assert buttons.describe_buttons({'X': config})[0]['editable'] is False


def test_saving_keeps_unmanaged_devices_untouched_and_replaces_the_managed_ones():
    rotary = {'type': 'RotaryEncoder', 'kwargs': {'a': 5, 'b': 6}, 'actions': {}}
    devices = {'Rotary': rotary, **PI_CONFIG}

    buttons.apply_buttons(devices, [{'function': 'toggle', 'pin': 23}, {'function': 'volume_up', 'pin': 24}])

    assert list(devices) == ['Rotary', 'TogglePlayback', 'VolumeUp']
    assert devices['Rotary'] is rotary
    assert devices['TogglePlayback']['kwargs']['pin'] == 23
    assert devices['VolumeUp']['kwargs']['pin'] == 24


def test_removing_every_button_leaves_only_unmanaged_devices():
    rotary = {'type': 'RotaryEncoder', 'kwargs': {'a': 5, 'b': 6}, 'actions': {}}
    devices = {**PI_CONFIG, 'Rotary': rotary}

    buttons.apply_buttons(devices, [])

    assert devices == {'Rotary': rotary}


def test_the_same_function_on_two_pins_gets_unique_names():
    devices = {}

    buttons.apply_buttons(devices, [{'function': 'next_song', 'pin': 5}, {'function': 'next_song', 'pin': 6}])

    assert list(devices) == ['NextSong', 'NextSong2']


def test_saved_buttons_are_read_back_as_the_same_buttons():
    devices = {}
    wanted = [{'function': f, 'pin': pin} for pin, f in enumerate(buttons.FUNCTIONS, start=2)]

    buttons.apply_buttons(devices, wanted)

    assert [{'function': b['function'], 'pin': b['pin']} for b in buttons.describe_buttons(devices)] == wanted


def test_pins_of_unmanaged_and_output_devices_are_blocked():
    inputs = {'Rotary': {'type': 'RotaryEncoder', 'kwargs': {'a': 5, 'b': 6}}, **PI_CONFIG}
    outputs = {'Led': {'type': 'LED', 'kwargs': {'pin': 16}}}

    assert buttons.pins_in_use(inputs, outputs) == {5: 'Rotary', 6: 'Rotary', 16: 'Led'}


def test_the_rfid_reader_blocks_its_bus_chip_select_interrupt_and_reset_pins():
    readers = {'read_00': {'module': 'rc522_spi',
                           'config': {'spi_bus': 0, 'spi_ce': 0, 'pin_irq': 6, 'pin_rst': 25}}}

    blocked = buttons.reader_pins(readers, reader_settings.READER_TYPES)

    assert blocked == {9: 'rfid-spi', 10: 'rfid-spi', 11: 'rfid-spi', 8: 'rfid-spi', 6: 'rfid-irq', 25: 'rfid-rst'}


def test_a_polling_reader_without_irq_blocks_no_interrupt_pin():
    readers = {'r': {'module': 'rc522_spi', 'config': {'spi_ce': 1, 'pin_irq': 0, 'pin_rst': 0}}}

    assert buttons.reader_pins(readers, reader_settings.READER_TYPES) == {
        9: 'rfid-spi', 10: 'rfid-spi', 11: 'rfid-spi', 7: 'rfid-spi'}


def test_unknown_readers_and_an_empty_config_block_nothing():
    assert buttons.reader_pins({'r': {'module': 'bogus'}}, reader_settings.READER_TYPES) == {}
    assert buttons.reader_pins(None, reader_settings.READER_TYPES) == {}


@pytest.mark.parametrize('requested, message', [
    ('toggle', 'must be a list'),
    (['toggle'], 'function and a pin'),
    ([{'function': 'bogus', 'pin': 5}], 'Unknown button function'),
    ([{'function': 'toggle', 'pin': 1}], 'between 2 and 27'),
    ([{'function': 'toggle', 'pin': 28}], 'between 2 and 27'),
    ([{'function': 'toggle', 'pin': '5'}], 'between 2 and 27'),
    ([{'function': 'toggle', 'pin': True}], 'between 2 and 27'),
    ([{'function': 'toggle', 'pin': None}], 'between 2 and 27'),
    ([{'function': 'toggle', 'pin': 6}], 'GPIO 6 is already used by rfid-irq'),
    ([{'function': 'toggle', 'pin': 5}, {'function': 'next_song', 'pin': 5}], 'more than one button'),
])
def test_invalid_button_requests_are_rejected(requested, message):
    with pytest.raises(ValueError, match=message):
        buttons.validate_buttons(requested, {6: 'rfid-irq'})


def test_valid_requests_are_cleaned_to_function_and_pin_only():
    clean = buttons.validate_buttons([{'function': 'toggle', 'pin': 5, 'extra': 'x'}], {})

    assert clean == [{'function': 'toggle', 'pin': 5}]
