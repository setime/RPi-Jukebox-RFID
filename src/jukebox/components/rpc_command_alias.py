"""
This file provides definitions for RPC command aliases

See [RPC Commands](../../builders/rpc-commands.md)
"""

# --------------------------------------------------------------
# Pre-defined aliases
# These aliases can be used by all modules
# Module-specific behaviour modifiers can be simply appended
# Use the functions utils.decode_rpc_command to decode the entries!
# --------------------------------------------------------------
cmd_alias_definitions = {
    # Player
    'play_card': {
        'title': 'Play music folder triggered by card swipe',
        'note': "This function you'll want to use most often",
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'play_card'},
    'play_album': {
        'title': 'Play Album triggered by card swipe',
        'note': "This function plays the content of a given album",
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'play_album'},
    'play_single': {
        'title': 'Play a single song triggered by card swipe',
        'note': "This function plays the content of a given song URL",
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'play_single'},
    'play_folder': {
        'title': 'Play a folder URL triggered by card swipe',
        'note': "This function plays the content of a given folder URL",
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'play_folder'},
    'play': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'play',
        'note': 'Play the currently selected song',
        'ignore_card_removal_action': True},
    'pause': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'pause',
        'note': "This is what you want as card removal action for place capable readers",
        'ignore_card_removal_action': True},
    'next_song': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'next',
        'ignore_card_removal_action': True},
    'prev_song': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'prev',
        'ignore_card_removal_action': True},
    'toggle': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'toggle',
        'ignore_card_removal_action': True},
    'shuffle': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'shuffle',
        'note': 'Shuffle',
        'ignore_card_removal_action': True},
    'repeat': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'repeat',
        'note': 'Repeat',
        'ignore_card_removal_action': True},
    'flush_coverart_cache': {
        'package': 'player',
        'plugin': 'ctrl',
        'method': 'flush_coverart_cache'},

    # VOLUME
    'set_volume': {
        'package': 'volume',
        'plugin': 'ctrl',
        'method': 'set_volume',
        'ignore_card_removal_action': True},
    'change_volume': {
        'note': "For place-capable readers increment volume as long as card is on reader",
        'package': 'volume',
        'plugin': 'ctrl',
        'method': 'change_volume',
        'ignore_card_removal_action': True,
        'ignore_same_id_delay': True},
    'set_soft_max_volume': {
        'package': 'volume',
        'plugin': 'ctrl',
        'method': 'set_soft_max_volume',
        'ignore_card_removal_action': True},
    'toggle_output': {
        'package': 'volume',
        'plugin': 'ctrl',
        'method': 'toggle_output',
        'ignore_card_removal_action': True},
    # HOST
    'shutdown': {
        'package': 'host',
        'plugin': 'shutdown',
        'ignore_card_removal_action': True},
    'reboot': {
        'package': 'host',
        'plugin': 'reboot',
        'ignore_card_removal_action': True},
    'say_my_ip': {
        'package': 'host',
        'plugin': 'say_my_ip',
        'ignore_card_removal_action': True},
    # TIMER
    'timer_shutdown': {
        'package': 'timers',
        'plugin': 'timer_shutdown',
        'method': 'start',
        'title': 'Start the shutdown timer',
        'ignore_card_removal_action': True},
    'timer_fade_volume': {
        'package': 'timers',
        'plugin': 'timer_fade_volume',
        'method': 'start',
        'title': 'Start the volume fade out timer and shutdown',
        'ignore_card_removal_action': True},
    'timer_stop_player': {
        'package': 'timers',
        'plugin': 'timer_stop_player',
        'method': 'start',
        'title': 'Start the stop music timer',
        'ignore_card_removal_action': True},
    # SYNCHRONISATION
    'sync_rfidcards_all': {
        'package': 'sync_rfidcards',
        'plugin': 'ctrl',
        'method': 'sync_all',
        'title': 'Sync all audiofiles and card entries',
        'ignore_card_removal_action': True},
    'sync_rfidcards_change_on_rfid_scan': {
        'package': 'sync_rfidcards',
        'plugin': 'ctrl',
        'method': 'sync_change_on_rfid_scan',
        'title': "Change activation of 'on RFID scan'",
        'ignore_card_removal_action': True},
}
