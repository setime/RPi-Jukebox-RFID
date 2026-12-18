# Update Phoniebox

## Update a Debian package installation

Download the newer arm64 `.deb` and its `SHA256SUMS` from the same
[GitHub Release](https://github.com/setime/RPi-Jukebox-RFID/releases). Verify
the package, install it, then rerun the provisioner as the normal Phoniebox
user:

```bash
sha256sum -c SHA256SUMS
sudo apt install ./phoniebox_<version>_arm64.deb
bash /opt/phoniebox/installation/provision-jukebox.sh
```

The provisioner reuses existing settings and media and applies any new
defaults. For a branch-based installation, use this same process to migrate
to the package; existing data in `~/RPi-Jukebox-RFID/shared` is reused. Keep
the old installation directory until the package setup has been verified.
See the [installation guide](./installation.md) and
[deployment overview](../developers/deployment.md) for details.
