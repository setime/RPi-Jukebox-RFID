# Update Phoniebox

Update through APT; your settings and media are kept:

```bash
sudo apt update
sudo apt install --only-upgrade phoniebox
```

If you installed from a downloaded `.deb`, verify it with
`sha256sum -c SHA256SUMS` and install it with
`sudo apt install ./phoniebox_<version>_arm64.deb`.

See the [installation guide](./installation.md) and
[deployment overview](../developers/deployment.md) for details.
