# Development Environment

You have 3 development options. Each option has its pros and cons. To interact with GPIO or other hardware, it's required to develop directly on a Raspberry Pi. For general development of Python code (Jukebox) or JavaScript (Web App), we recommend Docker. Developing on your local machine (Linux, Mac, Windows) works as well and requires all dependencies to be installed locally.

- [Development Environment](#development-environment)
  - [Develop in Docker](#develop-in-docker)
  - [Develop on Raspberry Pi](#develop-on-raspberry-pi)
    - [Steps to install](#steps-to-install)
  - [Develop on local machine](#develop-on-local-machine)
    - [Using WSL](#using-wsl)

## Develop in Docker

There is a complete [Docker setup](./docker.md).

## Develop on Raspberry Pi

The full setup is running on the RPi and you access files via SSH.

### Steps to install

We recommend to use at least a Pi 3 or Pi Zero 2 for development. While this hardware won\'t be needed in production, it comes in helpful while developing.

1. Follow the [installation preperation](../builders/installation.md#install-raspberry-pi-os-lite) steps
1. [Install Phoniebox](../builders/installation.md#install-or-update-phoniebox) on the supported Raspberry Pi target.
1. Wait for the commit's [exact CI bundle](./webapp.md#ci-bundles) before installing it on the Raspberry Pi.

## Develop on local machine

The jukebox also runs on any Linux machine. The Raspberry Pi specific stuff will not work of course. That is no issue depending our your development area. USB RFID Readers, however, will work. You will have to install and configure [MPD (Music Player Daemon)](https://www.musicpd.org/).

Install uv 0.14.0, then sync the runtime and development dependencies:

``` bash
uv sync --locked --extra dev
```

For RFID reader development, add that reader's optional extra, for example
`--extra reader-pn532-i2c-py532`.

The `dev` extra prefers a PyZMQ binary wheel. If a wheel is not
available for a development system, install its `libzmq3-dev` package and
build only the Python binding against that system library:

``` bash
env -u ZMQ_DRAFT_API -u ZMQ_PREFIX \
  PYZMQ_NO_BUNDLE=ON uv pip install --no-binary pyzmq pyzmq
```

`PYZMQ_NO_BUNDLE=ON` prevents the fallback build from downloading or
compiling a bundled libzmq. Clearing the legacy variables also keeps draft
support disabled and lets the build discover the installed system library.

You will have to start Jukebox core application and the WebUI separately. The MPD usually runs as a service.

### Using WSL

You can also use WSL on Windows 10 or 11. This section describes how to use WSL with Visual Studio Code.

1. Install a Debian or Ubuntu image from Microsoft Store
2. Install the extension [Remote Explorer](https://marketplace.visualstudio.com/items?itemName=ms-vscode.remote-explorer) in Visual Studio Code
3. Select Remote Explorer
4. Select "WSL Targets"
5. Right-click on the previously installed WSL image and select "Connect in Current/New Window"
6. Follow the instructions from above
