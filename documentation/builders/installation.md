# Installing and updating Phoniebox

## Install Raspberry Pi OS Lite

> [!IMPORTANT]
> Supported targets: Raspberry Pi Zero 2 W, 3, 4 and 5 (including 400 and
> Compute Modules) running **64-bit** Raspberry Pi OS (`arm64`) based on Debian
> 12 **Bookworm** or Debian 13 **Trixie**. 32-bit systems are not supported.
> Other boards and releases may work; the installer then prints a warning.

Before installing Phoniebox, prepare the Raspberry Pi with the official
[Raspberry Pi Imager](https://www.raspberrypi.com/software/). Select Raspberry
Pi OS Lite (64-bit, Bookworm or Trixie), without a desktop environment.

1. Connect a Micro SD card to your computer.
2. Start Raspberry Pi Imager and select your SD card.
3. Configure the hostname, localization, user, Wi-Fi, and SSH access.
4. Write the image, then boot the Pi from the SD card.

## Install or update Phoniebox

Download the arm64 `.deb` package (one file for all supported boards and
Debian releases) and `SHA256SUMS` from the same
[GitHub Release](https://github.com/setime/RPi-Jukebox-RFID/releases). Copy
both files to the Pi in the same directory, then verify and install:

```bash
sha256sum -c SHA256SUMS
sudo apt install ./phoniebox_<version>_arm64.deb
```

Run the install command with `sudo` from your normal Phoniebox user: that user
is added to the `phoniebox` group, which allows the Web App to apply system
settings through a small root helper. Log out and in again (or reboot) so the
group membership takes effect. Then open the Web App: a short setup wizard asks for
the language, the device name and whether to share the media folder over
Samba. Everything can be changed later on the settings page. Package upgrades
run the same way and keep your settings and media.

For later updates, download the newer package and checksum from its release
page and repeat the same verification and installation commands. This is a
manual update; it does not configure automatic APT updates.

## Settings and media location

The package keeps application code in `/opt/phoniebox` and user data in
`~/.local/share/phoniebox/shared`. Settings are stored in
`~/.local/share/phoniebox/shared/settings`; media is in
`~/.local/share/phoniebox/shared/audiofolders`. The path
`/opt/phoniebox/shared` points to the active data directory.

To see the active location on your Pi, run:

```bash
readlink -f /opt/phoniebox/shared
```

See the [configuration guide](configuration.md) for editing settings files.

See the [deployment overview](../developers/deployment.md) for details.

Spotify is optional. Before enabling it, create a Spotify developer app and
choose the OAuth redirect URI for the Phoniebox. See the
[Spotify setup guide](spotify.md#physical-phoniebox-setup).

The Web App can upload files or complete folder trees, organize the audio
library, and delete files or folders, so Samba is disabled by default. Enable it in the Web App settings when you also want direct network access to the
complete `shared` directory, including configuration files. See
[Samba](samba.md) for details.

> [!NOTE]
> The `.deb` contains the pre-built Web App; it is not compiled on the
> Raspberry Pi. See the developers [Web App](../developers/webapp.md)
> documentation for details.
