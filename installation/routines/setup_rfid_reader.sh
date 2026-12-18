#!/usr/bin/env bash

_run_setup_rfid_reader() {
    local script="${INSTALLATION_PATH}"/installation/components/setup_rfid_reader.sh
    local args=()
    sudo chmod +x "$script"
    if [[ "${RFID_READER_ADD_MODE:-false}" == true ]]; then
        args+=(--add)
    fi
    run_and_print_lc "$script" "${args[@]}"
}

setup_rfid_reader() {
    if [ "$ENABLE_RFID_READER" == true ] ; then
        run_with_log_frame _run_setup_rfid_reader "Install RFID Reader"
    fi
}
