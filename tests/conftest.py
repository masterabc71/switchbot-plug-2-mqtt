"""Simulierter Plug hinter einem gefaelschten MQTT-Zugang."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from custom_components.switchbot_mqtt.protocol import parse_reply

MAC = "AABBCC112233"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


class FakePlug:
    """Antwortet wie Firmware 0.8: gleiche Nummer, MAC, Antwortbytes in Hex."""

    def __init__(self, hass):
        self.hass = hass
        self.on = {}  # MAC -> eingeschaltet
        self.stumm = False  # True: antwortet nicht
        self.callbacks = {}
        self.published = []
        self.power_on = {}  # MAC -> Wert, Vorgabe 02
        self.ignoriert_power_on = False
        self.power_on_stumm = False
        self.led = {}  # MAC -> LED-Wert, Vorgabe 01
        self.ignoriert_led = False

    @property
    def is_on(self):
        return self.on.get(MAC, False)

    async def subscribe(self, hass, topic, cb, qos=0, encoding="utf-8"):
        assert encoding is None
        self.callbacks[topic] = cb
        return lambda: self.callbacks.pop(topic, None)

    async def publish(self, hass, topic, payload, qos=0, retain=False):
        assert not retain and qos == 0
        self.published.append((topic, payload))
        # Anfrage zerlegen: "BCD FF0100xxx <nr><mac><len><befehl>"
        rest = payload.split(" ", 2)[2]
        nr, mac, cmd = rest[:2], rest[2:14], rest[16:]
        if self.stumm or (self.power_on_stumm and cmd.startswith("570f7010")):
            return
        if cmd.startswith("570f700101"):
            self.on[mac], d = True, bytes([1])
        elif cmd.startswith("570f700100"):
            self.on[mac], d = False, bytes([1])
        elif cmd == "570f7181":
            d = bytes([1, 0, 0x80 if self.on.get(mac) else 0]) + bytes(13) + bytes([8])
        elif cmd.startswith("570f710600"):
            d = bytes([1]) + (60000 * 2).to_bytes(3, "big") + (30000).to_bytes(3, "big") + bytes(2) \
                + (2301).to_bytes(2, "big") + (250).to_bytes(2, "big") + (575).to_bytes(2, "big")
        elif cmd.startswith("570f7002"):
            if not self.ignoriert_led:
                self.led[mac] = int(cmd[8:10], 16)
            d = bytes([1])
        elif cmd == "570f7102":
            # wie am echten Plug: nach Schreiben von 02 meldet er 00
            v = self.led.get(mac, 1)
            d = bytes([1, {1: 1, 2: 0}.get(v, v)])
        elif cmd.startswith("570f7010"):
            if cmd[8:10] != "ff" and not self.ignoriert_power_on:
                self.power_on[mac] = int(cmd[8:10], 16)
            d = bytes([1, self.power_on.get(mac, 2)])
        else:
            d = bytes([5])
        # zuerst eine fremde Antwort (andere Nummer), dann die echte
        other = f"{(int(nr, 16) + 7) & 0xff:02x}"
        reply_topic = topic.replace("app_to_link", "link_to_app")
        for n in (other, nr):
            text = f"BCD FF0100{0:03x} {n}{mac}{d.hex()}\0".encode()
            self.hass.loop.call_soon(self.callbacks[reply_topic], SimpleNamespace(topic=reply_topic, payload=text))


@pytest.fixture
def plug(hass):
    fake = FakePlug(hass)
    async def wait(_hass):
        return True
    with patch("homeassistant.components.mqtt.async_subscribe", fake.subscribe), \
         patch("homeassistant.components.mqtt.async_publish", fake.publish), \
         patch("homeassistant.components.mqtt.async_wait_for_mqtt_client", wait):
        yield fake
