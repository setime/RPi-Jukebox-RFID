#!/usr/bin/env bash

JUKEBOX_SERVICE_NAME="${SYSTEMD_USR_PATH}/jukebox-daemon.service"

_jukebox_core_install_python_requirements() {
  print_lc "  Sync locked Python requirements with uv"

  cd "${INSTALLATION_PATH}" || exit_on_error

  if [[ -d "${VIRTUAL_ENV}" ]]; then
    python3 -m venv --upgrade --system-site-packages "${VIRTUAL_ENV}"
  else
    python3 -m venv --system-site-packages "${VIRTUAL_ENV}"
  fi
  source "$VIRTUAL_ENV/bin/activate"

  # Bootstrap uv before syncing the project, which includes uv as a pinned
  # tool dependency so future syncs keep the executable available.
  "${VIRTUAL_ENV}/bin/python" -m pip install --no-deps "uv==0.14.0"

  local pyzmq_path
  pyzmq_path=$("${VIRTUAL_ENV}/bin/python" -c \
    'from importlib.metadata import distribution; print(distribution("pyzmq").locate_file(""))' \
    2>/dev/null || true)
  if [[ "${pyzmq_path}" == "${VIRTUAL_ENV}/"* ]]; then
    "${VIRTUAL_ENV}/bin/uv" pip uninstall \
      --python "${VIRTUAL_ENV}/bin/python" pyzmq
  fi

  # Keep reader-specific extras installed across core updates.
  "${VIRTUAL_ENV}/bin/uv" sync \
    --project "${INSTALLATION_PATH}" \
    --locked \
    --no-dev \
    --inexact \
    --python "${VIRTUAL_ENV}/bin/python" \
    || exit_on_error "Could not synchronize the locked Python project."

  # Remove the obsolete GPIO package, if installed.
  "${VIRTUAL_ENV}/bin/uv" pip uninstall \
    --python "${VIRTUAL_ENV}/bin/python" \
    RPi.GPIO
}

_jukebox_core_check_zmq() {
    log "  Verify standard ZMQ TCP and inproc transports"
    if ! python "${INSTALLATION_PATH}/ci/installation/zmq_smoke.py"; then
        exit_on_error "ERROR: Standard ZMQ transport smoke test failed!"
    fi
    log "  CHECK"
}

_jukebox_core_install_settings() {
  print_lc "  Migrate Jukebox settings"
  "${VIRTUAL_ENV}/bin/python" "${INSTALLATION_PATH}/installation/migrate_settings.py" \
    --settings-dir "${SETTINGS_PATH}" \
    --defaults-dir "${INSTALLATION_PATH}/resources/default-settings" \
    --backup-root "${HOME_PATH}/.local/state/phoniebox/settings-backups" \
    || exit_on_error "ERROR: Settings migration failed. Existing settings were not intentionally overwritten."
}

_jukebox_core_register_as_service() {
  print_lc "  Register Jukebox Core user service"

  sudo cp -f "${INSTALLATION_PATH}/resources/default-services/jukebox-daemon.service" "${JUKEBOX_SERVICE_NAME}"
  sudo sed -i "s|%%INSTALLATION_PATH%%|${INSTALLATION_PATH}|g" "${JUKEBOX_SERVICE_NAME}"
  sudo chmod 644 "${JUKEBOX_SERVICE_NAME}"

  systemctl --user daemon-reload
  systemctl --user enable jukebox-daemon.service
}

_jukebox_core_check() {
    print_verify_installation

    local apt_packages=$(get_args_from_file "${INSTALLATION_PATH}/packages-core.txt")
    verify_apt_packages $apt_packages

    verify_dirs_exists "${VIRTUAL_ENV}"

    "${VIRTUAL_ENV}/bin/uv" pip check --python "${VIRTUAL_ENV}/bin/python" \
      || exit_on_error "ERROR: Python dependencies are inconsistent."
    verify_pip_modules_not RPi.GPIO

    _jukebox_core_check_zmq

    verify_files_chown "${CURRENT_USER}" "${CURRENT_USER_GROUP}" "${SETTINGS_PATH}/jukebox.yaml"
    verify_files_chown "${CURRENT_USER}" "${CURRENT_USER_GROUP}" "${SETTINGS_PATH}/logger.yaml"

    verify_files_chown root root "${SYSTEMD_USR_PATH}/jukebox-daemon.service"

    verify_file_contains_string "${INSTALLATION_PATH}" "${JUKEBOX_SERVICE_NAME}"

    verify_service_enablement jukebox-daemon.service enabled --user
}

_run_setup_jukebox_core() {
    _jukebox_core_install_python_requirements
    _jukebox_core_install_settings
    _jukebox_core_register_as_service
    _jukebox_core_check
}

setup_jukebox_core() {
    run_with_log_frame _run_setup_jukebox_core "Install Jukebox Core"
}
