"""Reader types that can be configured from the Web App

Pure helpers (no hardware, no running daemon) so they can be unit tested. The
RPC plugin functions in ``components.rfid.reader`` build on these.

Each reader type lists its configurable fields. ``kind`` is one of ``int``,
``bool``, ``str`` or ``choice``; ``min``/``max`` bound integers. Fields that
are not listed (e.g. ``log_all_cards``) keep their previous or default value.
"""
import copy

NO_READER = 'none'

# Which system interface a reader needs; the root helper can enable it.
INTERFACE_SPI = 'spi'
INTERFACE_I2C = 'i2c'
INTERFACE_SERIAL = 'serial'

READER_TYPES = {
    'rc522_spi': {
        'label': 'RC522 (SPI)',
        'extra': 'reader-rc522-spi',
        'python_module': 'pirc522',
        'interface': INTERFACE_SPI,
        'fields': [
            {'key': 'spi_bus', 'kind': 'int', 'default': 0, 'min': 0, 'max': 1},
            {'key': 'spi_ce', 'kind': 'int', 'default': 0, 'min': 0, 'max': 1},
            {'key': 'pin_irq', 'kind': 'int', 'default': 24, 'min': 0, 'max': 27},
            {'key': 'pin_rst', 'kind': 'int', 'default': 25, 'min': 0, 'max': 27},
            {'key': 'antenna_gain', 'kind': 'int', 'default': 4, 'min': 0, 'max': 7},
            {'key': 'mode_legacy', 'kind': 'bool', 'default': False},
        ],
    },
    'mfrc522_i2c': {
        'label': 'RC522 (I2C)',
        'extra': 'reader-mfrc522-i2c',
        'python_module': 'mfrc522_i2c',
        'interface': INTERFACE_I2C,
        'fields': [
            {'key': 'i2c_bus', 'kind': 'int', 'default': 1, 'min': 0, 'max': 20},
            {'key': 'i2c_address', 'kind': 'int', 'default': 0x28, 'min': 0x03, 'max': 0x77},
        ],
    },
    'pn532_i2c_py532': {
        'label': 'PN532 (I2C)',
        'extra': 'reader-pn532-i2c-py532',
        'python_module': 'py532lib',
        'interface': INTERFACE_I2C,
        'fields': [],
    },
    'rdm6300_serial': {
        'label': 'RDM6300 (serial)',
        'extra': 'reader-rdm6300-serial',
        'python_module': 'serial',
        'interface': INTERFACE_SERIAL,
        'fields': [
            {'key': 'device', 'kind': 'str', 'default': '/dev/ttyS0'},
            {'key': 'baudrate', 'kind': 'int', 'default': 9600, 'min': 1200, 'max': 115200},
            {'key': 'number_format', 'kind': 'choice', 'default': 'card_id_dec',
             'choices': ['card_id_dec', 'card_id_raw', 'card_id_float']},
        ],
    },
}


class ReaderSettingsError(ValueError):
    pass


def reader_types():
    """Serializable description of all configurable reader types"""
    return {name: copy.deepcopy(spec) for name, spec in READER_TYPES.items()}


def default_config(module):
    spec = _spec(module)
    return {field['key']: field['default'] for field in spec['fields']}


def _spec(module):
    if module not in READER_TYPES:
        raise ReaderSettingsError(f'Unknown reader type {module!r}.')
    return READER_TYPES[module]


def _validate_field(field, value):
    key, kind = field['key'], field['kind']
    if kind == 'bool':
        if not isinstance(value, bool):
            raise ReaderSettingsError(f'{key} must be true or false.')
        return value
    if kind == 'int':
        if isinstance(value, bool) or not isinstance(value, int):
            raise ReaderSettingsError(f'{key} must be a whole number.')
        if not field['min'] <= value <= field['max']:
            raise ReaderSettingsError(
                f'{key} must be between {field["min"]} and {field["max"]}.')
        return value
    if kind == 'choice':
        if value not in field['choices']:
            raise ReaderSettingsError(f'{key} must be one of {field["choices"]}.')
        return value
    if not isinstance(value, str) or not value.startswith('/dev/') or '..' in value:
        raise ReaderSettingsError(f'{key} must be a device path below /dev.')
    return value


def validate_config(module, config):
    """Return the validated config for a reader type, filling in defaults.

    Unknown keys are rejected so a typo never ends up silently in rfid.yaml.
    """
    spec = _spec(module)
    config = config or {}
    if not isinstance(config, dict):
        raise ReaderSettingsError('Reader config must be a mapping.')
    known = {field['key']: field for field in spec['fields']}
    unknown = sorted(set(config) - set(known))
    if unknown:
        raise ReaderSettingsError(f'Unknown setting(s): {", ".join(unknown)}.')
    result = {}
    for key, field in known.items():
        result[key] = _validate_field(field, config.get(key, field['default']))
    if module == 'rc522_spi' and result['pin_irq'] != 0 and result['pin_irq'] == result['pin_rst']:
        raise ReaderSettingsError('pin_irq and pin_rst must use different pins.')
    return result


def build_reader_entry(module, config, previous=None):
    """The rfid.yaml entry for a reader, keeping what the user set before

    Settings that the Web App does not manage (same_id_delay, card removal
    action, extra reader keys such as log_all_cards) are carried over.
    """
    entry = copy.deepcopy(dict(previous)) if previous else {}
    old_config = dict(entry.get('config') or {}) if entry.get('module') == module else {}
    old_config.update(validate_config(module, config))
    entry['module'] = module
    entry['config'] = old_config
    entry.setdefault('same_id_delay', 1.0)
    entry.setdefault('log_ignored_cards', False)
    entry.setdefault('place_not_swipe', {'enabled': False,
                                         'card_removal_action': {'alias': 'pause'}})
    return entry


def describe_readers(readers):
    """List the configured readers as ``[{key, module, config}]`` for the UI"""
    result = []
    for key, entry in (readers or {}).items():
        module = entry.get('module')
        spec = READER_TYPES.get(module)
        managed = {f['key'] for f in spec['fields']} if spec else set()
        config = {k: v for k, v in dict(entry.get('config') or {}).items() if k in managed}
        result.append({'key': key, 'module': module, 'supported': spec is not None,
                       'config': config})
    return result
