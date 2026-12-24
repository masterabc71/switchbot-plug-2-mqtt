"""Message format of the SwitchBot Plug Mini (EU), firmware 0.8, in self-hosted MQTT mode.

No dependency on Home Assistant, so it can be tested on its own.
Format verified on real plugs (firmware 0.8). See docs/PROTOCOL.md.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

# Only these commands may be sent: switch, state, measurements, settings.
# Power-on behaviour: 570f7010 + value + ff (second channel unchanged), ffff = read only.
# Value 03 is a special case and deliberately not allowed.
# LED: 570f7002 + 01 (on while switched on) or 02 (always off), 570f7102 = read only.
ALLOWED_COMMANDS = (
    r"570f70010[01]00", r"570f7181", r"570f710600[0-9a-f]{16}", r"570f7010(0[0-2]|ff)ff",
    r"570f70020[12]", r"570f7102",
)

CMD_STATE = "570f7181"
CMD_POWER_ON_READ = "570f7010ffff"
CMD_LED_READ = "570f7102"

# Value in the plug -> option in Home Assistant (from the firmware 0.8 code, verified on real plugs)
POWER_ON_MODES = {0: "on", 1: "off", 2: "restore"}

# LED behaviour: value in the write command -> option in Home Assistant
LED_MODES = {1: "switch_state", 2: "off"}
# When read, the plug reports 01 = LED on, 00 = LED off (seen on a real plug: 0100 after 570f700202)
LED_READ_VALUES = {1: "switch_state", 0: "off"}

_REPLY = re.compile(r"BCD .{9} ([0-9a-f]{2})([0-9a-f]{12})((?:[0-9a-f]{2})+)", re.I)


class ProtocolError(Exception):
    """Reply does not match the expected format."""


def normalize_mac(mac: str) -> str:
    """'aa:bb:cc:11:22:33' -> 'AABBCC112233'."""
    clean = mac.replace(":", "").replace("-", "").upper()
    if not re.fullmatch(r"[0-9A-F]{12}", clean):
        raise ValueError("invalid mac")
    return clean


def format_mac(mac: str) -> str:
    """'AABBCC112233' -> 'AA:BB:CC:11:22:33'."""
    clean = normalize_mac(mac)
    return ":".join(clean[i:i + 2] for i in range(0, 12, 2))


def build_message(mac: str, nr: int, command: str) -> str:
    """Header, length of the rest, sequence number, MAC, command length, command."""
    if not any(re.fullmatch(p, command) for p in ALLOWED_COMMANDS):
        raise PermissionError("command not allowed")
    rest = f"{nr & 0xff:02x}{normalize_mac(mac)}{len(command):02x}{command}"
    return f"BCD FF0100{len(rest):03x} {rest}"


def parse_reply(text: str) -> tuple[int, str, bytes] | None:
    """Return (number, MAC, reply bytes), or None for unrelated messages."""
    m = _REPLY.fullmatch(text.strip("\0\r\n "))
    if not m:
        return None
    return int(m[1], 16), m[2].upper(), bytes.fromhex(m[3])


def switch_command(on: bool) -> str:
    return f"570f70010{int(on)}00"


def measurement_command(now: int) -> str:
    """Current Unix time and start of day (midnight UTC, as tested), 4 bytes each."""
    return f"570f710600{now:08x}{now // 86400 * 86400:08x}"


@dataclass(frozen=True)
class PlugState:
    is_on: bool
    firmware: float | None


@dataclass(frozen=True)
class PlugMeasurement:
    energy_today: float  # kWh
    energy_yesterday: float  # kWh
    voltage: float  # V
    current: float  # A
    power: float  # W


def parse_state(d: bytes) -> PlugState:
    if len(d) < 3:
        raise ProtocolError("state reply too short")
    return PlugState(is_on=bool(d[2] & 0x80), firmware=d[16] / 10 if len(d) >= 17 else None)


def parse_measurement(d: bytes) -> PlugMeasurement:
    if len(d) < 15:
        raise ProtocolError("measurement reply too short")
    return PlugMeasurement(
        energy_today=int.from_bytes(d[1:4], "big") / 60000,
        energy_yesterday=int.from_bytes(d[4:7], "big") / 60000,
        voltage=int.from_bytes(d[9:11], "big") / 10,
        current=int.from_bytes(d[11:13], "big") / 1000,
        power=int.from_bytes(d[13:15], "big") / 10,
    )


def power_on_command(option: str) -> str:
    values = {v: k for k, v in POWER_ON_MODES.items()}
    if option not in values:
        raise ValueError("invalid power on option")
    return f"570f7010{values[option]:02x}ff"


def parse_power_on(d: bytes) -> str | None:
    """Option after the 01, or None for unknown values (e.g. the special case 03)."""
    if len(d) < 2:
        raise ProtocolError("power on reply too short")
    return POWER_ON_MODES.get(d[1])


def led_command(option: str) -> str:
    values = {v: k for k, v in LED_MODES.items()}
    if option not in values:
        raise ValueError("invalid led option")
    return f"570f7002{values[option]:02x}"


def parse_led(d: bytes) -> str | None:
    """Option after the 01, None = unknown."""
    if len(d) < 2:
        raise ProtocolError("led reply too short")
    return LED_READ_VALUES.get(d[1])
