"""Nachrichtenformat des SwitchBot Plug Mini (EU), Firmware 0.8, im eigenen MQTT-Modus.

Ohne Abhaengigkeit von Home Assistant, damit es sich einzeln testen laesst.
Aufbau am echten Plug erprobt (Firmware 0.8).
"""
from __future__ import annotations

from dataclasses import dataclass
import re

# Nur diese Befehle duerfen gesendet werden: Schalten, Zustand, Messwerte.
# Wiedereinschaltverhalten: 570f7010 + Wert + ff (zweiter Kanal unveraendert), ffff = nur lesen.
# Wert 03 ist ein Sonderfall und absichtlich nicht erlaubt.
# LED: 570f7002 + 01 (leuchtet, wenn eingeschaltet) oder 02 (bleibt dunkel), 570f7102 = nur lesen.
ALLOWED_COMMANDS = (
    r"570f70010[01]00", r"570f7181", r"570f710600[0-9a-f]{16}", r"570f7010(0[0-2]|ff)ff",
    r"570f70020[12]", r"570f7102",
)

CMD_STATE = "570f7181"
CMD_POWER_ON_READ = "570f7010ffff"
CMD_LED_READ = "570f7102"

# Wert im Plug -> Option in Home Assistant (laut Code von Firmware 0.8, am Plug nicht erprobt)
POWER_ON_MODES = {0: "on", 1: "off", 2: "restore"}

# LED-Verhalten: Wert im Schreibbefehl -> Option in Home Assistant (vom Nutzer angegeben)
LED_MODES = {1: "switch_state", 2: "off"}
# Beim Lesen meldet der Plug 01 = LED an, 00 = LED aus (am Plug gesehen: nach 570f700202 kommt 0100)
LED_READ_VALUES = {1: "switch_state", 0: "off"}

_REPLY = re.compile(r"BCD .{9} ([0-9a-f]{2})([0-9a-f]{12})((?:[0-9a-f]{2})+)", re.I)


class ProtocolError(Exception):
    """Antwort passt nicht zum erwarteten Aufbau."""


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
    """Kopf, Laenge des Rests, laufende Nummer, MAC, Befehlslaenge, Befehl."""
    if not any(re.fullmatch(p, command) for p in ALLOWED_COMMANDS):
        raise PermissionError("command not allowed")
    rest = f"{nr & 0xff:02x}{normalize_mac(mac)}{len(command):02x}{command}"
    return f"BCD FF0100{len(rest):03x} {rest}"


def parse_reply(text: str) -> tuple[int, str, bytes] | None:
    """Gibt (Nummer, MAC, Antwortbytes) zurueck, oder None fuer fremde Meldungen."""
    m = _REPLY.fullmatch(text.strip("\0\r\n "))
    if not m:
        return None
    return int(m[1], 16), m[2].upper(), bytes.fromhex(m[3])


def switch_command(on: bool) -> str:
    return f"570f70010{int(on)}00"


def measurement_command(now: int) -> str:
    """Aktuelle Unixzeit und Tagesbeginn (Mitternacht UTC, so erprobt), je 4 Byte."""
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
    """Option nach der 01, oder None fuer unbekannte Werte (z. B. den Sonderfall 03)."""
    if len(d) < 2:
        raise ProtocolError("power on reply too short")
    return POWER_ON_MODES.get(d[1])


def led_command(option: str) -> str:
    values = {v: k for k, v in LED_MODES.items()}
    if option not in values:
        raise ValueError("invalid led option")
    return f"570f7002{values[option]:02x}"


def parse_led(d: bytes) -> str | None:
    """Option nach der 01, None = unbekannt."""
    if len(d) < 2:
        raise ProtocolError("led reply too short")
    return LED_READ_VALUES.get(d[1])
