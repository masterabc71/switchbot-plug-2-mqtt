"""Periodic polling of the plug."""
from __future__ import annotations

from dataclasses import dataclass, replace
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import PlugClient, PlugError
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, scan_interval
from .protocol import PlugMeasurement, PlugState, ProtocolError

_LOGGER = logging.getLogger(__name__)

SETTINGS_RETRY = 600  # seconds until the next read attempt while a setting is still unknown


@dataclass(frozen=True)
class PlugData:
    state: PlugState
    measurement: PlugMeasurement
    power_on: str | None = None  # power-on behaviour, None = not read yet or unknown
    led: str | None = None  # LED behaviour, likewise


type SwitchbotMqttConfigEntry = ConfigEntry[SwitchbotMqttCoordinator]


class SwitchbotMqttCoordinator(DataUpdateCoordinator[PlugData]):
    config_entry: SwitchbotMqttConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SwitchbotMqttConfigEntry, client: PlugClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.mac}",
            update_interval=scan_interval(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        )
        self.client = client
        self._settings_next_try = 0.0
        self._firmware: float | None = None

    async def _async_update_data(self) -> PlugData:
        try:
            state = await self.client.async_get_state()
            measurement = await self.client.async_get_measurement()
        except (PlugError, ProtocolError) as err:
            raise UpdateFailed(f"Plug {self.client.mac}: {err}") from err
        self._update_firmware(state.firmware)
        # Settings only change through us, so they are read only while unknown.
        power_on = self.data.power_on if self.data else None
        led = self.data.led if self.data else None
        if (power_on is None or led is None) and time.monotonic() >= self._settings_next_try:
            try:
                if power_on is None:
                    power_on = await self.client.async_get_power_on()
                if led is None:
                    led = await self.client.async_get_led()
            except (PlugError, ProtocolError) as err:
                _LOGGER.warning("Plug %s: settings not readable: %s", self.client.mac, err)
            if power_on is None or led is None:
                self._settings_next_try = time.monotonic() + SETTINGS_RETRY
        return PlugData(state=state, measurement=measurement, power_on=power_on, led=led)

    def _update_firmware(self, firmware: float | None) -> None:
        """The device is created before the plug answers, so its version is added here."""
        if firmware is None or firmware == self._firmware:
            return
        registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(registry, self.config_entry.entry_id):
            registry.async_update_device(device.id, sw_version=f"{firmware:.1f}")
            self._firmware = firmware

    async def async_switch(self, on: bool) -> None:
        state = await self.client.async_switch(on)
        if self.data is not None:
            self.async_set_updated_data(replace(self.data, state=state))
        else:
            await self.async_request_refresh()

    async def async_set_power_on(self, option: str) -> None:
        try:
            stored = await self.client.async_set_power_on(option)
        except (PlugError, ProtocolError):
            await self._async_reread(power_on=self.client.async_get_power_on)
            raise
        if self.data is not None:
            self.async_set_updated_data(replace(self.data, power_on=stored))

    async def async_set_led(self, option: str) -> None:
        try:
            stored = await self.client.async_set_led(option)
        except (PlugError, ProtocolError):
            await self._async_reread(led=self.client.async_get_led)
            raise
        if self.data is not None:
            self.async_set_updated_data(replace(self.data, led=stored))

    async def _async_reread(self, **readers) -> None:
        """After a failed write, show the actual value so that every option stays selectable."""
        if self.data is None:
            return
        values = {}
        for key, read in readers.items():
            try:
                values[key] = await read()
            except (PlugError, ProtocolError):
                values[key] = None
        self.async_set_updated_data(replace(self.data, **values))
