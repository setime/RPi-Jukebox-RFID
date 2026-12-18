"""Buttons that can be configured from the Web App

Pure helpers (no hardware, no running daemon), so they can be unit tested. The RPC functions in
``components.gpio.gpioz.plugin`` build on these.

The Web App manages simple push buttons: one GPIO pin, wired to GND, that runs one action. Everything else in the
GPIO configuration (rotary encoders, twin buttons, short/long press buttons, custom actions, output devices) is
left exactly as it is and only reported as read-only.
"""
from typing import Any, Dict, List, Optional

#: Usable GPIO (BCM) pins on the 40-pin header
MIN_PIN = 2
MAX_PIN = 27

#: What a button can do. ``alias`` is an RPC command alias, see ``rpc_command_alias.py``.
#: ``type`` defaults to a plain ``Button``; a ``LongPressButton`` fires after ``hold_time`` seconds.
FUNCTIONS: Dict[str, Dict[str, Any]] = {
    'toggle': {'name': 'TogglePlayback', 'alias': 'toggle'},
    'next_song': {'name': 'NextSong', 'alias': 'next_song'},
    'prev_song': {'name': 'PreviousSong', 'alias': 'prev_song'},
    'volume_up': {'name': 'VolumeUp', 'alias': 'change_volume', 'args': 5, 'repeat': True},
    'volume_down': {'name': 'VolumeDown', 'alias': 'change_volume', 'args': -5, 'repeat': True},
    'play': {'name': 'Play', 'alias': 'play'},
    'pause': {'name': 'Pause', 'alias': 'pause'},
    'shuffle': {'name': 'Shuffle', 'alias': 'shuffle'},
    'repeat': {'name': 'Repeat', 'alias': 'repeat'},
    'toggle_output': {'name': 'ToggleOutput', 'alias': 'toggle_output'},
    'say_my_ip': {'name': 'SayMyIp', 'alias': 'say_my_ip'},
    'shutdown': {'name': 'Shutdown', 'alias': 'shutdown', 'type': 'LongPressButton', 'hold_time': 3},
    'reboot': {'name': 'Reboot', 'alias': 'reboot', 'type': 'LongPressButton', 'hold_time': 3},
}

_MANAGED_TYPES = ('Button', 'LongPressButton')


def _args_text(args) -> str:
    return '' if args is None else str(args)


def function_of(config) -> Optional[str]:
    """The function id of a device configuration, or None if the Web App cannot represent it"""
    kwargs = config.get('kwargs') or {}
    actions = config.get('actions') or {}
    pin = kwargs.get('pin')
    if config.get('type') not in _MANAGED_TYPES or isinstance(pin, bool) or not isinstance(pin, int):
        return None
    if set(actions) != {'on_press'} or not isinstance(actions['on_press'], dict):
        return None
    # Extra settings (e.g. bounce_time) would be lost when the Web App rewrites the entry
    if not set(kwargs) <= {'pin', 'hold_time', 'hold_repeat'}:
        return None
    action = actions['on_press']
    for function_id, spec in FUNCTIONS.items():
        if (config.get('type') == spec.get('type', 'Button')
                and action.get('alias') == spec['alias']
                and _args_text(action.get('args')) == _args_text(spec.get('args'))):
            return function_id
    return None


def describe_buttons(input_devices) -> List[Dict[str, Any]]:
    """All configured input devices; ``editable`` ones can be changed from the Web App"""
    result = []
    for name, config in (input_devices or {}).items():
        config = config or {}
        function_id = function_of(config)
        kwargs = config.get('kwargs') or {}
        pins = [kwargs[key] for key in ('pin', 'a', 'b') if isinstance(kwargs.get(key), int)]
        result.append({'name': str(name), 'type': config.get('type'), 'function': function_id,
                       'editable': function_id is not None, 'pin': kwargs.get('pin') if function_id else None,
                       'pins': pins})
    return result


def pins_in_use(input_devices, output_devices) -> Dict[int, str]:
    """GPIO pins used by devices the Web App does not manage, with the device name"""
    used = {}
    for name, config in (input_devices or {}).items():
        if function_of(config or {}) is None:
            for pin in describe_buttons({name: config})[0]['pins']:
                used[pin] = str(name)
    for name, config in (output_devices or {}).items():
        for value in ((config or {}).get('kwargs') or {}).values():
            if isinstance(value, int) and not isinstance(value, bool) and MIN_PIN <= value <= MAX_PIN:
                used[value] = str(name)
    return used


_INTERFACE_PINS = {'spi': {9: 'rfid-spi', 10: 'rfid-spi', 11: 'rfid-spi'},
                   'i2c': {2: 'rfid-i2c', 3: 'rfid-i2c'},
                   'serial': {14: 'rfid-serial', 15: 'rfid-serial'}}
_SPI_CE_PINS = {0: 8, 1: 7}


def reader_pins(readers, reader_types) -> Dict[int, str]:
    """GPIO pins an RFID reader needs: its bus, chip select, interrupt and reset line"""
    reserved = {}
    for entry in (readers or {}).values():
        module = (entry or {}).get('module')
        spec = (reader_types or {}).get(module)
        if spec is None:
            continue
        config = (entry or {}).get('config') or {}
        reserved.update(_INTERFACE_PINS.get(spec.get('interface'), {}))
        if spec.get('interface') == 'spi' and config.get('spi_ce') in _SPI_CE_PINS:
            reserved[_SPI_CE_PINS[config['spi_ce']]] = 'rfid-spi'
        for key, reason in (('pin_irq', 'rfid-irq'), ('pin_rst', 'rfid-rst')):
            value = config.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                reserved[value] = reason
    return reserved


def validate_buttons(requested, blocked: Dict[int, str]) -> List[Dict[str, Any]]:
    """Validate what the Web App sends; returns clean ``[{function, pin}]`` or raises ValueError"""
    if not isinstance(requested, list):
        raise ValueError('The button list must be a list.')
    clean, seen = [], {}
    for item in requested:
        if not isinstance(item, dict):
            raise ValueError('Every button needs a function and a pin.')
        function_id, pin = item.get('function'), item.get('pin')
        if function_id not in FUNCTIONS:
            raise ValueError(f'Unknown button function {function_id!r}.')
        if isinstance(pin, bool) or not isinstance(pin, int) or not MIN_PIN <= pin <= MAX_PIN:
            raise ValueError(f'GPIO pin must be a number between {MIN_PIN} and {MAX_PIN}.')
        if pin in blocked:
            raise ValueError(f'GPIO {pin} is already used by {blocked[pin]}.')
        if pin in seen:
            raise ValueError(f'GPIO {pin} is used by more than one button.')
        seen[pin] = function_id
        clean.append({'function': function_id, 'pin': pin})
    return clean


def build_device(function_id: str, pin: int) -> Dict[str, Any]:
    """The ``input_devices`` entry for a function on a pin"""
    spec = FUNCTIONS[function_id]
    kwargs: Dict[str, Any] = {'pin': pin}
    if spec.get('repeat'):
        kwargs.update({'hold_time': 0.75, 'hold_repeat': True})
    if 'hold_time' in spec:
        kwargs['hold_time'] = spec['hold_time']
    action: Dict[str, Any] = {'alias': spec['alias']}
    if 'args' in spec:
        action['args'] = spec['args']
    return {'type': spec.get('type', 'Button'), 'kwargs': kwargs, 'actions': {'on_press': action}}


def apply_buttons(input_devices, buttons: List[Dict[str, Any]]):
    """Replace the managed buttons in ``input_devices`` (a mutable mapping) with ``buttons``

    Devices the Web App cannot represent are not touched. Names come from the function, a counter keeps
    them unique if the same function is used twice.
    """
    for name in [n for n, c in input_devices.items() if function_of(c or {}) is not None]:
        del input_devices[name]
    for button in buttons:
        base = FUNCTIONS[button['function']]['name']
        name, count = base, 1
        while name in input_devices:
            count += 1
            name = f'{base}{count}'
        input_devices[name] = build_device(button['function'], button['pin'])
