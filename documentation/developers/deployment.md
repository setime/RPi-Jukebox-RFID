# Deployment Overview

This page describes the current Version 3 deployment and the staged deployment
work. The initial supported target is 64-bit Raspberry Pi OS Bookworm
(`arm64`) on Raspberry Pi Zero 2 W.

## Current deployment

### Install and runtime

```mermaid
flowchart TD
    Operator["Operator downloads .deb and SHA256SUMS"]
    Verify["Verify package checksum"]
    Package["Install versioned arm64 .deb"]
    Provisioner["Interactive package provisioner"]
    Preflight["Bookworm, architecture, and Zero 2 W preflight"]
    Apt["APT resolves current repository versions"]
    Python["Virtual environment syncs hashed Python lock with uv"]
    Services["Provisioner configures systemd and host services"]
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
`/opt/phoniebox`; the interactive provisioner performs the target preflight,
installs host and Python dependencies, configures optional features, and
preserves user state outside the package. Existing branch-based installations
should migrate by installing the package and running the provisioner; it
reuses their `shared` directory.

Runtime and per-reader optional Python dependencies are declared in
`pyproject.toml` and pinned with hashes in `uv.lock`. The target currently
uses Python 3.11 on arm64. APT still resolves versions from the configured
Bookworm repositories; only problematic APT packages should be pinned.
Hardware integrations are mostly plugins loaded inside the daemon, not
independent systemd services. The daemon currently has hard systemd
dependencies on MPD and PipeWire Pulse; Spotify is a separate optional service.

Regenerate the Python lock with uv 0.14.0 using `uv lock`. Run
`ci/installation/check_python_lock.sh` to verify that `uv.lock` matches
`pyproject.toml`.

## Debian package releases

When a matching `v*` version tag is pushed, the workflow builds and publishes
an arm64 `.deb` and `SHA256SUMS` as GitHub Release assets at
[github.com/setime/RPi-Jukebox-RFID/releases](https://github.com/setime/RPi-Jukebox-RFID/releases).
GitHub Releases is the initial download location; it does not require
maintaining a separate APT repository. Users download the matching package,
verify it, install it, then run the provisioner as their normal user:

```bash
sha256sum -c SHA256SUMS
sudo apt install ./phoniebox_<version>_arm64.deb
bash /opt/phoniebox/installation/provision-jukebox.sh
```

The package owns application code under `/opt/phoniebox`; it does not own
settings or media. Provisioning reuses an existing
`~/RPi-Jukebox-RFID/shared` directory when present, otherwise it uses
`/var/lib/phoniebox/shared`. It retains the old installation directory so the
operator can roll back manually. The provisioner presents the same feature
choices as the interactive installer, including RFID reader selection, Samba,
Spotify, kiosk mode, and autohotspot. The RFID wizard supports multiple named
readers; on an existing setup it can append readers without replacing current
entries. To add readers later, run:

```bash
systemctl --user stop jukebox-daemon.service
bash /opt/phoniebox/installation/components/setup_rfid_reader.sh --add
systemctl --user restart jukebox-daemon.service
```

Changing the active readers is done by removing entries from
`shared/settings/rfid.yaml` and restarting `jukebox-daemon.service`. Other
optional features need their corresponding service or host configuration
changed; they are not all simple runtime flags.

## Proposed direction

```mermaid
flowchart TD
    Source["Tagged source commit"]
    Target["Raspberry Pi OS Bookworm: Zero 2 W, arm64"]
    Locks["Python hash lock and tested versions for sensitive APT packages"]
    CI["CI builds and tests a release matrix"]
    Artifacts["Versioned, checksummed release artifacts"]
    Deb["Application package, for example a .deb"]
    Web["Prebuilt Web App bundle"]
    Native["Prebuilt native artifacts by architecture"]
    Image["Later option: tested Raspberry Pi OS image"]
    Pi["Pi preflight: OS, architecture, disk, and service checks"]
    Backup["Back up configuration and record current release"]
    Install["Install dependencies and application in stages"]
    Migrate["Apply explicit, idempotent settings migrations"]
    Validate["Validate nginx/systemd configuration and service health"]
    Rollback["Restore previous release and matching configuration"]
    Runtime["Runtime services"]
    Config[("Configuration and user data remain outside the package")]

    Source --> CI
    Target --> CI
    Locks --> CI
    CI --> Artifacts
    Artifacts --> Deb
    Artifacts --> Web
    Artifacts --> Native
    CI -. "defer until there is demand" .-> Image

    Pi --> Backup
    Backup --> Install
    Deb --> Install
    Web --> Install
    Native --> Install
    Install --> Migrate
    Migrate --> Validate
    Validate --> Runtime
    Validate -. "failure" .-> Rollback
    Config --- Install
    Config --- Runtime
```

## Improvement priorities

1. **Declare a narrow initial target (implemented).** Support Raspberry Pi OS
   Bookworm on Raspberry Pi Zero 2 W (`arm64`). Preflight checks reject other
   targets before host changes. Expand the target only after it has been tested.
2. **Make settings migration safe (initial implementation).** The update and
   package provisioning paths merge missing default YAML keys without replacing
   user values and store a timestamped backup under
   `~/.local/state/phoniebox/settings-backups/`. Structural schema migrations
   and tying configuration restore to package rollback remain to be implemented.
3. **Build installable artifacts in CI (initial implementation).** Tagged
   releases build and publish an arm64 `.deb` with a checksum. The separate,
   interactive provisioner handles Pi-specific hardware and service
   configuration. Broader hardware validation and a package rollback workflow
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
