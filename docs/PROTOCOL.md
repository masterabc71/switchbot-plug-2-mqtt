# MQTT protocol of the SwitchBot Plug Mini (EU)

Observed on firmware 0.8 (model W7732300) after the plug was switched to a
self-hosted MQTT broker. Command meanings come from the firmware's code and were
checked on real plugs, as noted below. Other firmware versions may differ.

## Topics

| Direction | Topic |
|---|---|
| To the plug | `switchlink/<ID>/app_to_link`, QoS 0, **no retain** |
| From the plug | `switchlink/<ID>/link_to_app` |
| Announcements | `$aws/rules/<rule>/switchlink/<ID>/<leaf>` |

`<ID>` is the plug's Bluetooth MAC without colons, in upper case
(`AA:BB:CC:11:22:33` → `AABBCC112233`).

The plug only answers requests; it does not push measurements on its own.
It announces itself on `$aws/rules/…` when it powers up, for example on
`$aws/rules/bi_wifi_data_report/switchlink/<ID>/link_to_shadow`, but **not** when it
merely reconnects to the broker. A subscription to `#` does not show topics that
start with `$`.

## Request

```
BCD FF0100<len> <nr><ID><cmdlen><command>
```

- `<len>`: length of everything after the space, 3 hex digits
- `<nr>`: sequence number, 2 hex digits. All replies arrive on the same topic, so
  match replies by this number.
- `<cmdlen>`: length of the command in characters, 2 hex digits

Example, read state with number 01:

```
BCD FF0100018 01AABBCC11223308570f7181
```

## Reply

Characters counted from 0: positions 14–15 = sequence number, 16–27 = ID, from 28 on
the reply bytes in hex. Byte 0 must be `01`; anything else is an error
(`05` = unknown command).

## Commands

| Purpose | Command | Reply |
|---|---|---|
| State | `570f7181` | byte 2 bit `0x80` = on, byte 16 / 10 = firmware |
| Measurements | `570f710600` + now + start of day | see below |
| Switch on / off | `570f70010100` / `570f70010000` | `01` |
| Power-on behaviour, write | `570f7010` + value + `ff` | `01` |
| Power-on behaviour, read | `570f7010ffff` | `01` + value |
| LED on while switched on | `570f700201` | `01` |
| LED always off | `570f700202` | `01` |
| LED, read | `570f7102` | `0101` = on, `0100` = off |

Power-on values: `00` = turn on, `01` = stay off, `02` = restore last state. Value `03`
is a special case in the firmware; **do not use it**. The integration refuses to send it.
The setting is stored in the plug and only applies after a real power loss.

Note that the LED is written with `01`/`02` but read back as `01`/`00`.

### Measurements

The last 16 characters are two timestamps, 8 hex digits each: the current Unix time and
the start of the day. The integration uses midnight UTC as start of day; whether local
midnight works was not tested.

| Value | Bytes | Conversion |
|---|---|---|
| Energy today | 1–3 | / 60000 = kWh |
| Energy yesterday | 4–6 | / 60000 = kWh |
| Voltage | 9–10 | / 10 = V |
| Current | 11–12 | / 1000 = A |
| Power | 13–14 | / 10 = W |

## What was checked on real plugs

| Command | Checked |
|---|---|
| State, measurements, switching | yes |
| Power-on behaviour, read and write | yes, including "turn on" after unplugging |
| LED, write both values and read back | yes |

## Commands to avoid

Do not send `570f9440` or other commands outside the table above. Some of them reset
parts of the plug's configuration, after which it has to be provisioned again.
