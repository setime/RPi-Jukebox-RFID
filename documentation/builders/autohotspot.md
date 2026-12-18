# Auto-Hotspot

The Auto-Hotspot lets the Jukebox open its own WiFi network when no known WiFi network is in range.
You can then still reach the Web App, or connect via SSH, for example when you carry the Jukebox to a place without WiFi.

It is set up as a NetworkManager access-point profile named `phoniebox-hotspot`, so it needs NetworkManager
(the default on Raspberry Pi OS Bookworm and Trixie) and `dnsmasq-base`, which NetworkManager uses to hand out addresses.

> [!IMPORTANT]
> Configure the WiFi connection to your home network before enabling this feature.
> A known network always wins: the hotspot has the lowest priority and only starts when none is in range.

## Set it up

During the first-run **Setup Wizard** there is a *Hotspot* step. You can also enable it at any time on the
**Settings** page, card *Auto Hotspot*:

1. Switch *Auto Hotspot* on.
2. Choose the network name (SSID, up to 32 characters; default `Phoniebox`).
3. Set a password of 8 to 63 characters (letters, digits and symbols, no umlauts).
4. Press *Apply*.

Applying only stores the hotspot. It does not disconnect the Jukebox from the network it is on, so the Web App stays
reachable while you configure it.

The password cannot be read back. If you change the network name of a running hotspot you have to enter the password again.

## How to connect

When the Jukebox cannot join a known WiFi, it starts the hotspot. Connect to it with the name and password you chose.
The Jukebox then always has the address

``` text
* IP : 10.42.0.1
```

so the Web App is at `http://10.42.0.1` and SSH at `pi@10.42.0.1`. The address is fixed and shown in the Web App.

## Leaving the hotspot again

While the hotspot is enabled, a systemd timer (`phoniebox-hotspot-watch.timer`) checks every two minutes whether the
hotspot is running. If it is, **no device is connected to it** and a saved WiFi network is back in range, the Jukebox
leaves the hotspot and joins that network again.

The check never interrupts you: as long as a phone or laptop is connected to the hotspot, it stays up.
Without `iw` the connected devices cannot be counted, and the hotspot is then kept as well.

## Disabling

Switch the hotspot off on the Settings page and press *Apply*. The name and the profile stay stored, but it no longer
starts automatically, and a running hotspot is stopped.

> [!IMPORTANT]
> If you disable the hotspot and are not near a known WiFi network after a reboot, you cannot reach the Jukebox over WiFi.

## Troubleshooting

### The hotspot switch is not available

The Web App shows that the hotspot needs NetworkManager when `nmcli` or `dnsmasq` is missing:

``` bash
command -v nmcli
ls /usr/sbin/dnsmasq
sudo apt install network-manager dnsmasq-base
```

### Check or start the hotspot manually

``` bash
nmcli connection show phoniebox-hotspot
sudo nmcli connection up phoniebox-hotspot
```

Starting it manually disconnects the Jukebox from its current WiFi network. Go back with `sudo nmcli connection up <name of your network>`.

### Settings helper

The Web App changes the hotspot through the root helper `/usr/lib/phoniebox/apply-settings hotspot status|enable|disable`.
It validates the name and password and writes the profile as a root-only file, so the password never shows up in a process list.
