#!/usr/bin/env bash

export LC_ALL=C

INSTALLATION_PATH="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)" || exit 1
CURRENT_USER="${SUDO_USER:-$(whoami)}"
CURRENT_USER_GROUP=$(id -gn "$CURRENT_USER")
HOME_PATH=$(getent passwd "$CURRENT_USER" | cut -d: -f6)
UPDATE_ID=$(date +%s)
UPDATE_LOGFILE="${HOME_PATH}/UPDATE-${UPDATE_ID}.log"

if [[ "$(id -u)" == 0 ]]; then
  echo "Run this updater as the user who owns the installation, not as root."
  exit 1
fi

if [[ -z "${HOME_PATH}" || ! -d "${HOME_PATH}" || ! -w "${HOME_PATH}" ]]; then
  echo "ERROR: Cannot access the installation user's home directory."
  exit 1
fi

if ! : >> "${UPDATE_LOGFILE}"; then
  echo "ERROR: Cannot create update log: ${UPDATE_LOGFILE}"
  exit 1
fi
exec > >(tee -a "${UPDATE_LOGFILE}") 2>&1

if ! bash "${INSTALLATION_PATH}/installation/preflight.sh"; then
  echo "ERROR: This updater supports Raspberry Pi OS Bookworm on Raspberry Pi Zero 2 W."
  echo "Update log: ${UPDATE_LOGFILE}"
  exit 1
fi

exit_on_error() {
  echo
  echo "ERROR: $*"
  echo "Update log: ${UPDATE_LOGFILE}"
  exit 1
}

log() {
  echo "$*"
}

print_lc() {
  printf '%b\n' "$*"
}

print_c() {
  printf '%b\n' "$*"
}

run_with_log_frame() {
  local function_name="$1"
  local description="$2"
  print_lc "\n${description}"
  "$function_name"
}

if ! git -C "${INSTALLATION_PATH}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  exit_on_error "The installation directory is not a Git checkout: ${INSTALLATION_PATH}"
fi

GIT_BRANCH=$(git -C "${INSTALLATION_PATH}" branch --show-current)
if [[ -z "${GIT_BRANCH}" ]]; then
  exit_on_error "The checkout is detached. Check out the installation branch before updating."
fi

if ! git -C "${INSTALLATION_PATH}" rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' >/dev/null 2>&1; then
  exit_on_error "Branch '${GIT_BRANCH}' has no upstream. Configure its tracking branch before updating."
fi

if [[ -n "$(git -C "${INSTALLATION_PATH}" status --porcelain)" ]]; then
  exit_on_error "The checkout has local changes. Commit, stash, or back them up before updating."
fi

echo "Updating ${INSTALLATION_PATH} from its configured upstream branch (${GIT_BRANCH})"
git -C "${INSTALLATION_PATH}" pull --ff-only || exit_on_error "Could not fast-forward the current branch."

for include in "${INSTALLATION_PATH}"/installation/includes/*; do
  source "${include}" || exit_on_error "Could not load ${include}"
done
for routine in "${INSTALLATION_PATH}"/installation/routines/*; do
  source "${routine}" || exit_on_error "Could not load ${routine}"
done

GIT_REPO_NAME="RPi-Jukebox-RFID"
GIT_UPSTREAM_USER=${GIT_UPSTREAM_USER:-MiczFlor}
GIT_BRANCH_RELEASE=${GIT_BRANCH_RELEASE:-future3/main}
GIT_BRANCH_DEVELOP=${GIT_BRANCH_DEVELOP:-future3/develop}
origin_url=$(git -C "${INSTALLATION_PATH}" config --get remote.origin.url)
if [[ "${origin_url}" =~ github\.com[:/]([^/]+)/RPi-Jukebox-RFID(\.git)?$ ]]; then
  GIT_USER="${BASH_REMATCH[1]}"
else
  GIT_USER="${GIT_UPSTREAM_USER}"
fi

cd "${INSTALLATION_PATH}" || exit_on_error "Could not enter the installation directory."

log "Installing/updating required system packages"
apt_packages=($(get_args_from_file "${INSTALLATION_PATH}/packages-core.txt"))
sudo apt-get -qq -y update || exit_on_error "Could not refresh system package indexes."
sudo apt-get -y install --no-install-recommends "${apt_packages[@]}" \
  || exit_on_error "Could not install required system packages."

run_with_log_frame _run_setup_jukebox_core "Update Jukebox Core" \
  || exit_on_error "Could not update Jukebox Core."
systemctl --user restart jukebox-daemon.service \
  || exit_on_error "Could not restart jukebox-daemon.service."

nginx_config="/etc/nginx/sites-available/default"
if [[ -f "${nginx_config}" ]] \
    && grep -Fq "${INSTALLATION_PATH}" "${nginx_config}"; then
  ENABLE_WEBAPP_PROD_DOWNLOAD=true
  run_with_log_frame _jukebox_webapp_download "Update Web App" \
    || exit_on_error "Could not update the Web App bundle."
  _jukebox_webapp_disable_ipv6_listener_if_unavailable "${nginx_config}"
  sudo nginx -t || exit_on_error "Invalid nginx configuration."
  sudo systemctl restart nginx.service \
    || exit_on_error "Could not restart nginx.service."
fi

echo
echo "Update complete. Existing settings in ${SETTINGS_PATH} were preserved and merged with new defaults."
echo "Settings backups, when needed, are stored in ${HOME_PATH}/.local/state/phoniebox/settings-backups."
echo "Update log: ${UPDATE_LOGFILE}"
