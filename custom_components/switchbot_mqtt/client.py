"""Request and reply over Home Assistant's MQTT connection."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
import random
import time

from homeassistant.components import mqtt
from homeassistant.core import HomeAssistant, callback

from .const import (
    REQUEST_ATTEMPTS,
    REQUEST_TIMEOUT,
    SUBSCRIBE_TIMEOUT,
    SWITCH_CONFIRM_TIMEOUT,
    TOPIC_COMMAND,
    TOPIC_REPLY,
)
from .protocol import (
    CMD_LED_READ,
    CMD_POWER_ON_READ,
    CMD_STATE,
    PlugMeasurement,
    PlugState,
    build_message,
    led_command,
    measurement_command,
    normalize_mac,
    parse_led,
    parse_measurement,
    parse_power_on,
    power_on_command,
    parse_reply,
    parse_state,
    switch_command,
)

_LOGGER = logging.getLogger(__name__)


class PlugError(Exception):
    """The plug did not answer or answered with an error."""


class PlugClient:
    """Sends commands to one plug and matches replies by their sequence number.

    All replies arrive on the same topic, so requests run one after another,
    and a reply only counts if both number and MAC match.
    """

    def __init__(self, hass: HomeAssistant, mac: str, device_id: str) -> None:
        self._hass = hass
        self.mac = normalize_mac(mac)
        self._topic_command = TOPIC_COMMAND.format(device_id=device_id)
        self._topic_reply = TOPIC_REPLY.format(device_id=device_id)
        self._nr = random.randrange(256)
        self._waiting: dict[int, asyncio.Future[bytes]] = {}
        self._lock = asyncio.Lock()
        self._unsubscribe: list[Callable[[], None]] = []
        self._subscribed = asyncio.Event()

    async def async_start(self) -> None:
        self._unsubscribe.append(
            await mqtt.async_subscribe(self._hass, self._topic_reply, self._message_received, qos=0, encoding=None)
        )
        self._unsubscribe.append(
            mqtt.async_on_subscribe_done(self._hass, self._topic_reply, 0, self._subscribed.set)
        )

    async def _async_wait_subscribed(self) -> None:
        """Wait until the broker confirmed the subscription.

        Home Assistant sends subscriptions with a delay. A request sent before that
        loses its reply and costs a full REQUEST_TIMEOUT.
        """
        if self._subscribed.is_set():
            return
        try:
            async with asyncio.timeout(SUBSCRIBE_TIMEOUT):
                await self._subscribed.wait()
        except TimeoutError:
            _LOGGER.debug("Subscription to %s not confirmed, trying anyway", self._topic_reply)

    @callback
    def async_stop(self) -> None:
        while self._unsubscribe:
            self._unsubscribe.pop()()
        for future in self._waiting.values():
            future.cancel()
        self._waiting.clear()

    @callback
    def _message_received(self, msg: mqtt.ReceiveMessage) -> None:
        payload = msg.payload
        text = payload.decode("ascii", "replace") if isinstance(payload, bytes) else str(payload)
        reply = parse_reply(text)
        if reply is None:
            _LOGGER.debug("Ignoring unknown message on %s", msg.topic)
            return
        nr, mac, data = reply
        future = self._waiting.get(nr)
        if mac != self.mac or future is None or future.done():
            _LOGGER.debug("Ignoring reply %02x from %s (not awaited)", nr, mac)
            return
        future.set_result(data)

    async def _request_once(self, command: str) -> bytes:
        self._nr = (self._nr + 1) & 0xFF
        nr = self._nr
        future: asyncio.Future[bytes] = self._hass.loop.create_future()
        self._waiting[nr] = future
        try:
            await mqtt.async_publish(
                self._hass, self._topic_command, build_message(self.mac, nr, command), qos=0, retain=False
            )
            async with asyncio.timeout(REQUEST_TIMEOUT):
                data = await future
        except TimeoutError as err:
            raise PlugError("no reply from plug") from err
        finally:
            self._waiting.pop(nr, None)
        if not data or data[0] != 1:
            raise PlugError(f"plug answered with {data[:1].hex() or 'nothing'}")
        return data

    async def async_request(self, command: str) -> bytes:
        async with self._lock:
            await self._async_wait_subscribed()
            for attempt in range(1, REQUEST_ATTEMPTS + 1):
                try:
                    return await self._request_once(command)
                except PlugError:
                    if attempt == REQUEST_ATTEMPTS:
                        raise
                    _LOGGER.debug("No valid reply to %s, retrying", command[:8])
        raise PlugError("unreachable")

    async def async_get_state(self) -> PlugState:
        return parse_state(await self.async_request(CMD_STATE))

    async def async_get_measurement(self) -> PlugMeasurement:
        return parse_measurement(await self.async_request(measurement_command(int(time.time()))))

    async def async_switch(self, on: bool) -> PlugState:
        """Switch and wait until the plug reports the new state."""
        await self.async_request(switch_command(on))
        deadline = time.monotonic() + SWITCH_CONFIRM_TIMEOUT
        while True:
            state = await self.async_get_state()
            if state.is_on == on:
                return state
            if time.monotonic() > deadline:
                raise PlugError("switch command accepted but state did not change")
            await asyncio.sleep(0.5)

    async def async_get_power_on(self) -> str | None:
        return parse_power_on(await self.async_request(CMD_POWER_ON_READ))

    async def async_set_power_on(self, option: str) -> str:
        """Store the power-on behaviour in the plug and read it back to verify."""
        await self.async_request(power_on_command(option))
        current = await self.async_get_power_on()
        if current != option:
            raise PlugError(f"power on setting not stored (plug reports {current})")
        return current

    async def async_get_led(self) -> str | None:
        data = await self.async_request(CMD_LED_READ)
        option = parse_led(data)
        if option is None:
            _LOGGER.warning("Plug %s: unknown led reply %s", self.mac, data.hex())
        return option

    async def async_set_led(self, option: str) -> str:
        """Set the LED behaviour and read it back to verify."""
        await self.async_request(led_command(option))
        current = await self.async_get_led()
        if current != option:
            raise PlugError(f"led setting not stored (plug reports {current})")
        return current
