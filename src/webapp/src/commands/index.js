const commands = {
  getSingleCoverArt: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_single_coverart',
  },
  getAlbumCoverArt: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_album_coverart',
  },
  directoryTreeOfAudiofolder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_all_dirs',
  },
  albumList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_albums',
  },
  librarySources: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_library_sources',
  },
  libraryItems: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_library_items',
  },
  songList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'list_songs_by_artist_and_album',
  },
  getSongByUrl: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_song_by_url',
    argKeys: ['song_url', 'provider']
  },
  folderList: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'get_folder_content',
  },
  cardsList: {
    _package: 'cards',
    plugin: 'list_cards',
  },
  registerCard: {
    _package: 'cards',
    plugin: 'register_card',
  },
  deleteCard: {
    _package: 'cards',
    plugin: 'delete_card',
  },
  playerstatus: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'playerstatus'
  },

  // Player Actions
  play: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play',
  },
  play_single: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_single',
    argKeys: ['song_url', 'provider']
  },
  play_folder: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_folder',
    argKeys: ['folder']
  },
  play_album: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'play_album',
    argKeys: ['albumartist', 'album', 'content_uri', 'provider']
  },
  pause: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'pause',
  },
  prev_song: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'prev',
  },
  next_song: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'next',
  },
  toggle: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'toggle',
  },
  shuffle: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'shuffle',
    argKeys: ['option'],
  },
  repeat: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'repeat',
    argKeys: ['option'],
  },
  seek: {
    _package: 'player',
    plugin: 'ctrl',
    method: 'seek',
  },

  // Volume
  setVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_volume',
    argKeys: ['volume'],
  },
  getVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_volume',
  },
  getMaxVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_soft_max_volume',
  },
  setMaxVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_soft_max_volume',
  },
  change_volume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'change_volume',
    argKeys: ['step'],
  },
  toggleMuteVolume: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'mute',
  },
  getAudioOutputs: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'get_outputs',
  },
  setAudioOutput: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'set_output',
    argKeys: ['sink_index'],
  },
  toggle_output: {
    _package: 'volume',
    plugin: 'ctrl',
    method: 'toggle_output',
  },

  // Timers
  'timer_fade_volume.cancel': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'cancel',
  },
  'timer_fade_volume.get_state': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'get_state',
  },
  'timer_fade_volume': {
    _package: 'timers',
    plugin: 'timer_fade_volume',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },
  'timer_shutdown.cancel': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'cancel',
  },
  'timer_shutdown.get_state': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'get_state',
  },
  'timer_shutdown': {
    _package: 'timers',
    plugin: 'timer_shutdown',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },
  'timer_stop_player.cancel': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'cancel',
  },
  'timer_stop_player.get_state': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'get_state',
  },
  'timer_stop_player': {
    _package: 'timers',
    plugin: 'timer_stop_player',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },


  'timer_idle_shutdown.cancel': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'cancel',
  },
  'timer_idle_shutdown.get_state': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'get_state',
  },
  'timer_idle_shutdown': {
    _package: 'timers',
    plugin: 'timer_idle_shutdown',
    method: 'start',
    argKeys: ['wait_seconds', 'restart'],
    argDefaults: { restart: true },
  },



  // Backup (WebDAV)
  getBackupStatus: {
    _package: 'backup',
    plugin: 'get_status',
  },
  setBackupSettings: {
    _package: 'backup',
    plugin: 'set_settings',
    argKeys: ['url', 'username', 'password', 'directory', 'verify_tls', 'enabled', 'interval_hours', 'keep'],
  },
  testBackupConnection: {
    _package: 'backup',
    plugin: 'test_connection',
  },
  backupNow: {
    _package: 'backup',
    plugin: 'backup_now',
  },
  listBackups: {
    _package: 'backup',
    plugin: 'list_backups',
  },
  restoreBackup: {
    _package: 'backup',
    plugin: 'restore',
    argKeys: ['name', 'restart'],
    argDefaults: { restart: true },
  },

  // Host
  getButtonConfig: {
    _package: 'gpio',
    plugin: 'get_button_config',
  },
  setButtonConfig: {
    _package: 'gpio',
    plugin: 'set_button_config',
    argKeys: ['buttons_config'],
  },
  getButtonStates: {
    _package: 'gpio',
    plugin: 'get_button_states',
    argKeys: ['window'],
  },
  getHotspotStatus: {
    _package: 'host',
    plugin: 'get_hotspot_status',
  },
  setHotspot: {
    _package: 'host',
    plugin: 'set_hotspot',
    argKeys: ['enabled', 'ssid', 'password'],
  },
  getSambaStatus: {
    _package: 'host',
    plugin: 'get_samba_status',
  },
  setSamba: {
    _package: 'host',
    plugin: 'set_samba',
    argKeys: ['enabled', 'password', 'username'],
  },
  restartService: {
    _package: 'host',
    plugin: 'restart_service',
  },
  getInterfaceStatus: {
    _package: 'host',
    plugin: 'get_interface_status',
  },
  enableInterface: {
    _package: 'host',
    plugin: 'enable_interface',
    argKeys: ['name'],
  },
  getReaderSettings: {
    _package: 'rfid',
    plugin: 'get_reader_settings',
  },
  setReader: {
    _package: 'rfid',
    plugin: 'set_reader',
    argKeys: ['module', 'config'],
  },
  installReaderDependencies: {
    _package: 'rfid',
    plugin: 'install_reader_dependencies',
    argKeys: ['module'],
  },
  getHostname: {
    _package: 'host',
    plugin: 'get_hostname',
  },
  setHostname: {
    _package: 'host',
    plugin: 'set_hostname',
    argKeys: ['name'],
  },
  getSetupState: {
    _package: 'host',
    plugin: 'get_setup_state',
  },
  completeSetup: {
    _package: 'host',
    plugin: 'complete_setup',
  },
  getWifiNetworks: {
    _package: 'host',
    plugin: 'get_wifi_networks',
  },
  scanWifiNetworks: {
    _package: 'host',
    plugin: 'scan_wifi_networks',
  },
  addWifiNetwork: {
    _package: 'host',
    plugin: 'add_wifi_network',
    argKeys: ['ssid', 'password', 'hidden'],
  },
  removeWifiNetwork: {
    _package: 'host',
    plugin: 'remove_wifi_network',
    argKeys: ['uuid'],
  },
  connectWifiNetwork: {
    _package: 'host',
    plugin: 'connect_wifi_network',
    argKeys: ['uuid'],
  },
  getNetworkConfig: {
    _package: 'host',
    plugin: 'get_network_config',
  },
  setNetworkConfig: {
    _package: 'host',
    plugin: 'set_network_config',
  },
  getIpAddress: {
    _package: 'host',
    plugin: 'get_ip_address',
  },
  getDiskUsage: {
    _package: 'host',
    plugin: 'get_disk_usage',
  },
  reboot: {
    _package: 'host',
    plugin: 'reboot',
  },
  shutdown: {
    _package: 'host',
    plugin: 'shutdown',
  },
  say_my_ip: {
    _package: 'host',
    plugin: 'say_my_ip',
    argKeys: ['option'],
  },

  // Web source (podcasts and streams)
  webSuggestions: {
    _package: 'player',
    plugin: 'web',
    method: 'list_suggestions',
  },
  webAddSource: {
    _package: 'player',
    plugin: 'web',
    method: 'add_source',
  },
  webRemoveSources: {
    _package: 'player',
    plugin: 'web',
    method: 'remove_sources',
  },
  webDownload: {
    _package: 'player',
    plugin: 'web',
    method: 'download',
  },
  webDeleteDownloads: {
    _package: 'player',
    plugin: 'web',
    method: 'delete_downloads',
  },
  webGetDownloads: {
    _package: 'player',
    plugin: 'web',
    method: 'get_downloads',
  },
  webCancelDownloads: {
    _package: 'player',
    plugin: 'web',
    method: 'cancel_downloads',
  },

  // Misc
  getAppSettings: {
    _package: 'misc',
    plugin: 'get_app_settings'
  },

  setAppSettings: {
    _package: 'misc',
    plugin: 'set_app_settings',
    argKeys: ['settings'],
  },

  // Synchronisation
  'sync_rfidcards_all': {
    _package: 'sync_rfidcards',
    plugin: 'ctrl',
    method: 'sync_all'
  },
  'sync_rfidcards_change_on_rfid_scan': {
    _package: 'sync_rfidcards',
    plugin: 'ctrl',
    method: 'sync_change_on_rfid_scan',
    argKeys: ['option']
  },
};

export default commands;
