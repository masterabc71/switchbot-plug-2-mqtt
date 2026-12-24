"""Nachrichten wie am echten Plug erprobt (Firmware 0.8)."""
import pytest

from custom_components.switchbot_mqtt import protocol as p

MAC = "AA:BB:CC:11:22:33"


def test_beispiele_aus_der_uebergabe():
    assert p.build_message(MAC, 1, "570f7181") == "BCD FF0100018 01AABBCC11223308570f7181"
    assert p.build_message(MAC, 2, "570f7106006b2bd3e06b2b0f00") == "BCD FF010002a 02AABBCC1122331a570f7106006b2bd3e06b2b0f00"
    assert p.build_message(MAC, 3, p.switch_command(True)) == "BCD FF010001c 03AABBCC1122330c570f70010100"
    assert p.build_message(MAC, 3, p.switch_command(False)) == "BCD FF010001c 03AABBCC1122330c570f70010000"


def test_messbefehl_mit_tagesbeginn_utc():
    now = 0x6B2BD3E0
    assert p.measurement_command(now) == "570f7106006b2bd3e06b2b0f00"  # wie im Beispiel


def test_nur_erlaubte_befehle():
    for cmd in ("570f9440", "57000d04", "570f0c20", "570f70010200", "570f701003ff", "570f701002", "570f700200", "570f700203", "570f70020101"):
        with pytest.raises(PermissionError):
            p.build_message(MAC, 1, cmd)


def test_antwort_zerlegen():
    data = bytes([1, 0, 0x80]) + bytes(13) + bytes([8])
    text = "BCD FF0100xxx 05AABBCC112233" + data.hex() + "\0"
    nr, mac, d = p.parse_reply(text)
    assert (nr, mac, d) == (5, "AABBCC112233", data)
    s = p.parse_state(d)
    assert s.is_on and s.firmware == 0.8
    assert p.parse_reply("irgendwas") is None


def test_messwerte():
    d = bytes([1]) + (60000 * 2).to_bytes(3, "big") + (30000).to_bytes(3, "big") + bytes(2) \
        + (2226).to_bytes(2, "big") + (6).to_bytes(2, "big") + (1234).to_bytes(2, "big")
    m = p.parse_measurement(d)
    assert (m.energy_today, m.energy_yesterday, m.voltage, m.current, m.power) == (2.0, 0.5, 222.6, 0.006, 123.4)
    with pytest.raises(p.ProtocolError):
        p.parse_measurement(d[:10])


def test_wiedereinschalten_beispiel():
    assert p.build_message(MAC, 5, p.power_on_command("restore")) == "BCD FF010001c 05AABBCC1122330c570f701002ff"
    assert p.power_on_command("on") == "570f701000ff" and p.power_on_command("off") == "570f701001ff"
    assert p.build_message(MAC, 6, p.CMD_POWER_ON_READ).endswith("0c570f7010ffff")
    assert [p.parse_power_on(bytes([1, v])) for v in (0, 1, 2, 3)] == ["on", "off", "restore", None]


def test_led():
    assert p.led_command("switch_state") == "570f700201" and p.led_command("off") == "570f700202"
    assert p.build_message(MAC, 5, p.led_command("off")) == "BCD FF010001a 05AABBCC1122330a570f700202"
    with pytest.raises(ValueError):
        p.led_command("on")
    assert p.build_message(MAC, 6, p.CMD_LED_READ) == "BCD FF0100018 06AABBCC11223308570f7102"
    assert [p.parse_led(bytes([1, v])) for v in (1, 0, 2)] == ["switch_state", "off", None]  # 0100 nach "dunkel" am Plug gesehen
