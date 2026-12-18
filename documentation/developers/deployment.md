# Deployment Overview

This page describes the current Version 3 deployment and the staged deployment
work. Supported targets are 64-bit Raspberry Pi OS (`arm64`) on Debian Bookworm
and Trixie, on Raspberry Pi Zero 2 W, 3, 4 and 5. A single `.deb` serves all of
them; `setup-user` logs the detected board and release and only warns about
unsupported ones. `.github/workflows/test_deb_install_v3.yml` installs the
package in clean Bookworm and Trixie arm64 containers.

## Current deployment

### Install and runtime

```mermaid
flowchart TD
    Operator["Operator downloads .deb and SHA256SUMS"]
    Verify["Verify package checksum"]
    Package["Install versioned arm64 .deb"]
    Helper["Root settings helper, called from the Web App settings"]
    Apt["APT resolves current repository versions"]
    Python["Virtual environment syncs hashed Python lock with uv"]
    Services["Web App settings apply systemd and host services"]
    WebBundle["Pre-built Web App included in package"]
    SpotifyBundle["Architecture-specific Librespot bundle, checksum verified"]
    State[("shared/: settings, cards, media, and runtime state")]

    Operator --> Verify
    Verify --> Package
    Package --> Provisioner
    Provisioner --> Preflight
    Preflight --> Apt
    Provisioner --> Python
    Provisioner --> Services
    Package --> WebBundle
    Provisioner --> SpotifyBundle
    Provisioner --> State

    Browser["Browser"] --> Nginx["nginx: static Web App and API proxy"]
    Nginx --> Daemon["jukebox-daemon user service"]
    Daemon --> MPD["MPD user service"]
    Daemon --> PipeWire["PipeWire PulseAudio service"]
    Daemon --> Plugins["Python plugins: RFID, GPIO, controls, and others"]
    Daemon --> State
    Spotify["Optional librespot user service"] --> PipeWire
    Daemon -. "Wants when Spotify is configured" .-> Spotify
```

The package release workflow builds on version tags and publishes the `.deb`
and checksum to GitHub Releases. The package installs application code under
`/opt/phoniebox` and preserves user state outside the package. There is no
separate installer: optional features are configured from the Web App settings,
which call the whitelisted root helper `/usr/lib/phoniebox/apply-settings`
(see below). The legacy branch-based installer and provisioner were removed.

Runtime and per-reader optional Python dependencies are declared in
`pyproject.toml` and pinned with hashes in `uv.lock`. The targets use
Python 3.11 (Bookworm) or 3.13 (Trixie) on arm64. APT still resolves versions
from the configured Debian repositories; only problematic APT packages should be pinned.
Hardware integrations are mostly plugins loaded inside the daemon, not
independent systemd services. The daemon currently has hard systemd
dependencies on MPD and PipeWire Pulse; Spotify is a separate optional service.

Regenerate the Python lock with uv 0.14.0 using `uv lock`. Run
`ci/installation/check_python_lock.sh` to verify that `uv.lock` matches
`pyproject.toml`.

## Debian package releases

When a matching `v*` version tag is pushed, the workflow builds an arm64
`.deb`, publishes the package and `SHA256SUMS` as GitHub Release assets at
[github.com/setime/RPi-Jukebox-RFID/releases](https://github.com/setime/RPi-Jukebox-RFID/releases).
Users download both assets from the same release and install the package
manually:

```bash
sha256sum -c SHA256SUMS
sudo apt install ./phoniebox_<version>_arm64.deb
```

Updates are manual: download the newer `.deb` and `SHA256SUMS` from the
release page, then repeat the same checksum verification and installation
commands. No APT source or signing-key setup is required.

The package owns application code under `/opt/phoniebox`; it does not own
settings or media. These live in `~/.local/share/phoniebox/shared`, exposed at
`/opt/phoniebox/shared`.

### Package setup (`setup-user`)

The postinst creates the `phoniebox` group, adds the installing user to it and
runs `/usr/lib/phoniebox/setup-user` (source:
`packaging/deb/files/phoniebox-setup-user`). The script is idempotent and can
be repeated with `sudo /usr/lib/phoniebox/setup-user <username>`. It:

* creates `~/.local/share/phoniebox/shared` and links `/opt/phoniebox/shared`
  to it (it refuses to replace a non-empty directory);
* creates the Python virtual environment and syncs the locked dependencies
  with uv, as the user;
* merges missing default settings (`installation/migrate_settings.py`);
* writes the user's MPD config unless one exists, and keeps system MPD off;
* installs the nginx site, validates it with `nginx -t` and rolls back on
  failure, dropping the IPv6 listener when IPv6 is disabled;
* enables MPD and the Jukebox daemon as user services for the user, enables
  lingering and tries to start them.

The user is `$SUDO_USER`, else `$PHONIEBOX_USER`, else uid 1000. If none
exists (for example in an image build), the step is skipped with a message.

### Root settings helper

The daemon runs as a normal user and must not hold blanket root access for
system settings. The package installs `/usr/lib/phoniebox/apply-settings`
(source: `packaging/deb/files/phoniebox-apply-settings`) and a sudoers rule
(`packaging/deb/files/sudoers`) that lets members of the `phoniebox` group run
exactly the listed actions without a password. The helper validates every
action and argument itself and reads secrets and free text from stdin, never
from arguments, so the sudoers rule needs no wildcards.

Implemented actions: `samba status|enable|disable` and `hostname get|set`,
used through the `host` plugin (`get_samba_status`, `set_samba`,
`get_hostname`, `set_hostname`). To add a privileged setting, add a whitelisted
action to the helper and an exact line to the sudoers file; the tests fail if
the two disagree.

### First-run setup wizard

The Web App shows a wizard (`src/webapp/src/components/SetupWizard`) while
`setup.done` is not set in `jukebox.yaml` (`get_setup_state`,
`complete_setup`). Steps: language, device name, optional Samba share, finish
with an optional restart. It can be skipped, and every option can be changed
later on the settings page. Installing or upgrading over existing settings
re-runs `setup-user` in the background and starts everything with the current
configuration, without any prompt. `setup-user` leaves a `.existing-install`
marker next to `jukebox.yaml`, so the wizard first asks whether to change
anything: "Keep" (or dismissing the dialog) leaves the configuration untouched,
"Review" walks through the steps with current values prefilled and applies only
what was changed.

Tests: `test/installation/test_apply_settings_helper.py`,
`test/installation/test_setup_user.py`, `test/hostif/test_linux_settings.py`
and the Vitest suites next to the wizard and Samba components.

Not yet ported from the removed installer: Spotify/Librespot, autohotspot,
kiosk mode, RFID reader setup and boot/audio hardware options.

## Improvement priorities

1. **Declare a narrow target.** Support 64-bit Raspberry Pi OS (`arm64`) on
   Bookworm and Trixie for Raspberry Pi Zero 2 W, 3, 4 and 5. Hardware
   validation exists for the Zero 2 W only; test the others before relying on
   them.
2. **Make settings migration safe (initial implementation).** Settings
   migration (`installation/migrate_settings.py`) is meant to merge missing default YAML keys without replacing
   user values and store a timestamped backup under
   `~/.local/state/phoniebox/settings-backups/`. Structural schema migrations
   and tying configuration restore to package rollback remain to be implemented.
3. **Build installable artifacts in CI (initial implementation).** Tagged
   releases build and publish an arm64 `.deb` with a checksum. Pi-specific hardware and
   service configuration is applied from the Web App through the root helper. Broader hardware validation and a package rollback workflow
   remain outstanding.
4. **Lock Python dependencies (implemented for the current target).** The
   runtime dependency lock is generated and installed with pinned uv tooling.
   Avoid trying to pin every APT package immediately:
   record tested versions and pin only packages that have caused compatibility
   issues, such as MPD or PipeWire. Use APT snapshots only where maintaining
   them is practical.
5. **Make upgrades staged and recoverable.** Preflight, back up, install,
   migrate, validate nginx/systemd configuration, then restart services.
   Retain the previous application release and matching configuration for
   rollback; avoid broad package removal.
6. **Keep service boundaries intentional.** Use hard dependencies only for
   services required by the core. Keep optional backends non-blocking and
   report their health separately. Split hardware plugins into services only
   where independent restart or fault isolation is needed.
7. **Test software and hardware separately.** Run CI on clean images for the
   initial target matrix. Maintain a hardware smoke-test checklist for each
   supported Pi model and board revision, including RFID, GPIO, and audio.

Application rollback does not protect against SD-card corruption after power
loss. Read-only or overlay roots and A/B image updates are separate resilience
work and can be considered later. A full tested OS image should also remain a
later option until users need it; a container alone does not remove the need
to configure host audio, GPIO, and system services.
