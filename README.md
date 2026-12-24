# Switchbot Plug 2 MQTT

[Deutsch](README.de.md)

A Home Assistant integration for the **SwitchBot Plug Mini (EU)** that talks to the plug
through your **own MQTT broker**, without the SwitchBot cloud and without Bluetooth.

> Unofficial project, not affiliated with or endorsed by SwitchBot.

## Features

- Switch with confirmation: after switching, the plug's state is read back
- Sensors: power, voltage, current, energy today (for the Energy dashboard) and energy yesterday
- Setting **"After power loss"**: turn on, stay off, last state
- Setting **"LED"**: on while switched on, always off
- Settings are read from the plug at start-up and read back after every change
- Discovery: plugs that announce themselves on the broker are offered under *Add device*
- Several plugs, each as its own device; name and MQTT ID can be changed later
- Polling interval adjustable in the options (default 30 s)
- Only a fixed list of commands is ever sent to the plug

## Requirements

- Home Assistant 2026.10 or newer with the **MQTT** integration set up
- SwitchBot Plug Mini (EU), model W7732300, **firmware 0.8** (other versions untested)
- The plug must **already be connected to your own MQTT broker**. Switching the plug
  from the SwitchBot cloud to your own broker is done over Bluetooth and is **not part
  of this repository**. The separate project
  **[switchbot-plug-mini-mqtt](https://github.com/masterabc71/switchbot-plug-mini-mqtt)**
  provides instructions and Windows programs for this.

## Installation

### HACS

1. HACS → ⋮ → *Custom repositories* → add `https://github.com/masterabc71/switchbot-plug-2-mqtt`, type *Integration*
2. Install **Switchbot Plug 2 MQTT** and restart Home Assistant

### Manual

Copy `custom_components/switchbot_mqtt` to `/config/custom_components/` and restart
Home Assistant.

## Setup

*Settings → Devices & services → Add integration → Switchbot Plug 2 MQTT*

- Plugs that were seen on the broker are listed for selection. A plug only announces
  itself when it powers up, not when it reconnects. If yours is missing, unplug it
  briefly or choose **manual entry**.
- Manual entry: the plug's Bluetooth MAC; the MQTT ID defaults to the MAC without colons.
- During setup the plug's state is read once; nothing is switched.

The settings "After power loss" and "LED" are on the device page under *Configuration*.

## Protocol

See [docs/PROTOCOL.md](docs/PROTOCOL.md) for topics, message format and commands.

## Development

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest -q -p no:sugar tests
```

The tests run against a simulated plug behind a fake MQTT connection.

## License

[MIT](LICENSE)
