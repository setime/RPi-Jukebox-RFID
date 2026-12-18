#!/usr/bin/env bash
set -o pipefail

INSTALLATION_PATH="/opt/phoniebox"
CURRENT_USER="${SUDO_USER:-$(id -un)}"
GIT_REPO_NAME="RPi-Jukebox-RFID"
GIT_USER="${GIT_USER:-setime}"
GIT_UPSTREAM_USER="${GIT_UPSTREAM_USER:-MiczFlor}"
GIT_BRANCH_RELEASE="${GIT_BRANCH_RELEASE:-future3/main}"
GIT_BRANCH_DEVELOP="${GIT_BRANCH_DEVELOP:-future3/develop}"
GIT_BRANCH="${GIT_BRANCH:-${GIT_BRANCH_RELEASE}}"

if [[ "$(id -u)" == 0 ]]; then
  echo "Run this provisioning script as the Phoniebox user, not as root." >&2
  exit 1
fi
if [[ ! -x "${INSTALLATION_PATH}/run_jukebox.sh" ]]; then
  echo "The Phoniebox Debian package is not installed at ${INSTALLATION_PATH}." >&2
  exit 1
fi
if ! bash "${INSTALLATION_PATH}/installation/preflight.sh"; then
  echo "This provisioner supports Raspberry Pi OS Bookworm on Raspberry Pi Zero 2 W (arm64)." >&2
  exit 1
fi

CURRENT_USER_GROUP=$(id -gn "${CURRENT_USER}")
HOME_PATH=$(getent passwd "${CURRENT_USER}" | cut -d: -f6)
if [[ -z "${HOME_PATH}" || ! -d "${HOME_PATH}" ]]; then
  echo "Cannot access the provisioning user's home directory." >&2
  exit 1
fi
export HOME="${HOME_PATH}"

legacy_shared="${HOME_PATH}/RPi-Jukebox-RFID/shared"
package_shared="${INSTALLATION_PATH}/shared"
state_shared="/var/lib/phoniebox/shared"
current_shared=$(readlink "${package_shared}" 2>/dev/null || true)

if [[ -d "${legacy_shared}" && "${current_shared}" == "${state_shared}" ]]; then
  if [[ -n "$(find "${state_shared}" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
    echo "Both the legacy install and /var/lib/phoniebox contain state." >&2
    echo "Refusing to choose or overwrite either data set automatically." >&2
    exit 1
  fi
  sudo rm "${package_shared}"
  sudo ln -s "${legacy_shared}" "${package_shared}"
  current_shared="${legacy_shared}"
fi

if [[ ! -L "${package_shared}" ]]; then
  echo "Expected ${package_shared} to be a package-created state symlink." >&2
  exit 1
fi
if [[ ! -d "${current_shared}" ]]; then
  echo "Phoniebox state directory does not exist: ${current_shared}" >&2
  exit 1
fi
if [[ "${current_shared}" == "${state_shared}" ]]; then
  sudo install -d -o "${CURRENT_USER}" -g "${CURRENT_USER_GROUP}" \
    -m 0755 "${state_shared}"
  for state_directory in audiofolders logs playlists settings; do
    sudo install -d -o "${CURRENT_USER}" -g "${CURRENT_USER_GROUP}" \
      -m 0755 "${state_shared}/${state_directory}"
  done
else
  for state_directory in audiofolders logs playlists settings; do
    mkdir -p "${INSTALLATION_PATH}/shared/${state_directory}"
  done
fi
printf 'Using Phoniebox state directory: %s\n' "$(readlink -f "${package_shared}")"

for include in "${INSTALLATION_PATH}"/installation/includes/*; do
  source "${include}"
done
for routine in "${INSTALLATION_PATH}"/installation/routines/*; do
  source "${routine}"
done

log() {
  printf '%s\n' "$*"
}
print_lc() {
  printf '%b\n' "$*"
}
print_c() {
  printf '%b\n' "$*"
}
clear_c() {
  :
}
run_and_print_lc() {
  "$@"
}
exit_on_error() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

if [[ -f "${MPD_CONF_PATH}" ]]; then
  ENABLE_MPD_OVERWRITE_INSTALL=false
fi
ENABLE_WEBAPP_PROD_DOWNLOAD=package

customize_options
if [[ -f "${INSTALLATION_PATH}/shared/settings/rfid.yaml" \
    && "${ENABLE_RFID_READER}" == true ]]; then
  RFID_READER_ADD_MODE=true
  printf 'Existing RFID readers will be preserved; selected readers will be added to them.\n'
fi
prepare_dependencies
set_raspi_config
sudo install -d -o "${CURRENT_USER}" -g "${CURRENT_USER_GROUP}" -m 0755 "${VIRTUAL_ENV}"
setup_jukebox_core
setup_mpd
setup_spotify
setup_samba
setup_jukebox_webapp
setup_kiosk_mode
if [[ "${ENABLE_RFID_READER}" == true ]]; then
  systemctl --user stop jukebox-daemon.service
fi
setup_rfid_reader
optimize_boot_time
setup_autohotspot
setup_postinstall
sudo loginctl enable-linger "${CURRENT_USER}"
systemctl --user daemon-reload
systemctl --user restart jukebox-daemon.service

printf '\nProvisioning complete. The previous installation and its shared state were retained.\n'
printf 'Reboot the Raspberry Pi to apply all hardware and service changes.\n'
