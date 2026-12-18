import importlib.util
from pathlib import Path

import pytest

PATH = (Path(__file__).parents[2] / 'src/jukebox/components/rfid/reader_settings.py')
spec = importlib.util.spec_from_file_location('reader_settings', PATH)
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


def test_rc522_defaults_match_the_default_wiring():
    assert rs.default_config('rc522_spi') == {
        'spi_bus': 0, 'spi_ce': 0, 'pin_irq': 24, 'pin_rst': 25,
        'antenna_gain': 4, 'mode_legacy': False}


def test_validate_fills_defaults_and_keeps_given_values():
    config = rs.validate_config('rc522_spi', {'spi_ce': 1, 'mode_legacy': True})
    assert config['spi_ce'] == 1 and config['mode_legacy'] is True
    assert config['pin_irq'] == 24


@pytest.mark.parametrize('module,config', [
    ('rc522_spi', {'spi_ce': 2}),
    ('rc522_spi', {'pin_irq': '24'}),
    ('rc522_spi', {'pin_irq': True}),
    ('rc522_spi', {'mode_legacy': 'yes'}),
    ('rc522_spi', {'typo': 1}),
    ('rc522_spi', {'pin_irq': 5, 'pin_rst': 5}),
    ('rdm6300_serial', {'device': 'ttyS0'}),
    ('rdm6300_serial', {'device': '/dev/../etc/passwd'}),
    ('rdm6300_serial', {'number_format': 'bogus'}),
    ('nope', {}),
])
def test_invalid_configs_are_rejected(module, config):
    with pytest.raises(rs.ReaderSettingsError):
        rs.validate_config(module, config)


def test_irq_and_reset_may_both_be_disabled():
    assert rs.validate_config('rc522_spi', {'pin_irq': 0, 'pin_rst': 0})['pin_irq'] == 0


def test_new_entry_has_the_defaults_of_the_terminal_tool():
    entry = rs.build_reader_entry('rc522_spi', {})
    assert entry['module'] == 'rc522_spi'
    assert entry['same_id_delay'] == 1.0
    assert entry['place_not_swipe'] == {'enabled': False,
                                        'card_removal_action': {'alias': 'pause'}}


def test_changing_settings_keeps_unmanaged_values():
    previous = {'module': 'rc522_spi', 'same_id_delay': 3.0,
                'place_not_swipe': {'enabled': True, 'card_removal_action': {'alias': 'stop'}},
                'config': {'spi_ce': 0, 'log_all_cards': True}}
    entry = rs.build_reader_entry('rc522_spi', {'spi_ce': 1}, previous)
    assert entry['same_id_delay'] == 3.0
    assert entry['place_not_swipe']['enabled'] is True
    assert entry['config']['log_all_cards'] is True
    assert entry['config']['spi_ce'] == 1
    assert previous['config']['spi_ce'] == 0  # input untouched


def test_switching_reader_type_drops_the_old_reader_config():
    previous = {'module': 'rc522_spi', 'config': {'log_all_cards': True, 'spi_ce': 1}}
    entry = rs.build_reader_entry('mfrc522_i2c', {}, previous)
    assert set(entry['config']) == {'i2c_bus', 'i2c_address'}


def test_describe_hides_unmanaged_keys_and_flags_unknown_modules():
    described = rs.describe_readers({
        'read_00': {'module': 'rc522_spi', 'config': {'spi_ce': 1, 'log_all_cards': True}},
        'read_01': {'module': 'generic_usb', 'config': {'device_name': 'x'}}})
    assert described[0] == {'key': 'read_00', 'module': 'rc522_spi', 'supported': True,
                            'config': {'spi_ce': 1}}
    assert described[1]['supported'] is False


def test_every_reader_type_has_a_matching_uv_extra():
    import tomllib
    root = Path(__file__).parents[2]
    extras = tomllib.loads((root / 'pyproject.toml').read_text())['project']['optional-dependencies']
    for name, type_spec in rs.READER_TYPES.items():
        assert type_spec['extra'] in extras, name
        assert (root / 'src/jukebox/components/rfid/hardware' / name / f'{name}.py').exists()
