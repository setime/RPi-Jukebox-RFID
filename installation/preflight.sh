#!/usr/bin/env bash

preflight_validate_target() {
  local os_id="$1"
  local os_codename="$2"
  local architecture="$3"
  local board_model="$4"
  local is_raspberry_pi_os="${5:-false}"

  if [[ "${os_codename}" != "bookworm" ]] \
      || { [[ "${os_id}" != "raspbian" ]] \
        && ! { [[ "${os_id}" == "debian" ]] && [[ "${is_raspberry_pi_os}" == "true" ]]; }; }; then
    echo "Unsupported operating system: expected Raspberry Pi OS Bookworm." >&2
    return 1
  fi

  if [[ "${architecture}" != "arm64" ]]; then
    echo "Unsupported architecture: expected arm64." >&2
    return 1
  fi

  if [[ "${board_model,,}" != *"raspberry pi zero 2 w"* ]]; then
    echo "Unsupported board: expected Raspberry Pi Zero 2 W." >&2
    return 1
  fi

  echo "Preflight passed: Raspberry Pi OS Bookworm on Raspberry Pi Zero 2 W (${architecture})."
}

preflight_main() {
  if [[ "${CI_RUNNING:-false}" == "true" ]]; then
    echo "Preflight target checks skipped in CI."
    return 0
  fi

  if [[ ! -r /etc/os-release || ! -r /proc/device-tree/model ]]; then
    echo "Cannot identify the operating system or Raspberry Pi model." >&2
    return 1
  fi

  local os_id
  local os_codename
  local architecture
  local board_model
  local is_raspberry_pi_os=false
  # shellcheck disable=SC1091
  source /etc/os-release
  os_id="${ID:-}"
  os_codename="${VERSION_CODENAME:-}"
  if [[ -r /etc/rpi-issue ]]; then
    is_raspberry_pi_os=true
  fi
  architecture=$(dpkg --print-architecture) || {
    echo "Cannot determine the Debian package architecture." >&2
    return 1
  }
  board_model=$(tr -d '\0' </proc/device-tree/model) || {
    echo "Cannot read the Raspberry Pi model." >&2
    return 1
  }

  preflight_validate_target \
    "$os_id" "$os_codename" "$architecture" "$board_model" "$is_raspberry_pi_os"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  preflight_main "$@"
fi
