# Installing and updating Phoniebox

## Install Raspberry Pi OS Lite

> [!IMPORTANT]
> The currently supported target is Raspberry Pi Zero 2 W running 64-bit
> Raspberry Pi OS Bookworm (`arm64`).

Before installing Phoniebox, prepare the Raspberry Pi with the official
[Raspberry Pi Imager](https://www.raspberrypi.com/software/). Select Raspberry
Pi OS Lite (64-bit, Bookworm), without a desktop environment.

1. Connect a Micro SD card to your computer.
2. Start Raspberry Pi Imager and select your SD card.
3. Configure the hostname, localization, user, Wi-Fi, and SSH access.
4. Write the image, then boot the Pi from the SD card.

## Install or update Phoniebox

The release pipeline builds an arm64 `.deb` when a matching `v*` version tag
is pushed and attaches it, along with `SHA256SUMS`, to the
[GitHub Release](https://github.com/setime/RPi-Jukebox-RFID/releases). Download
both files from the same release, then verify and install them:

```bash
sha256sum -c SHA256SUMS
sudo apt install ./phoniebox_<version>_arm64.deb
bash /opt/phoniebox/installation/provision-jukebox.sh
```

Run the provisioner as your normal Phoniebox user, not as `root`. Follow its
prompts to configure the available features. For a new installation, it sets
up the application and state directories; after installation,
[configure your Phoniebox](configuration.md).

To update an installation that already uses the `.deb`, install the newer
package and run the provisioner again. To migrate a branch-based installation,
install the `.deb` and run the provisioner; it reuses
`~/RPi-Jukebox-RFID/shared` when present, preserving settings and media. Keep
the old installation directory until the package setup has been verified.
See the [deployment overview](../developers/deployment.md) for details.

Spotify is optional. Before enabling it, create a Spotify developer app and
choose the OAuth redirect URI for the Phoniebox. See the
[Spotify setup guide](spotify.md#physical-phoniebox-setup).

The Web App can upload files or complete folder trees, organize the audio
library, and delete files or folders, so Samba is disabled by default during
provisioning. Choose Samba when you also want direct network access to the
complete `shared` directory, including configuration files. See
[Samba](samba.md) for details.

> [!NOTE]
> The `.deb` contains the pre-built Web App; it is not compiled on the
> Raspberry Pi. See the developers [Web App](../developers/webapp.md)
> documentation for details.
