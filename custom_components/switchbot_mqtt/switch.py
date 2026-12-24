"""Switch of the plug."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import PlugError
from .const import DOMAIN
from .coordinator import SwitchbotMqttConfigEntry
from .entity import SwitchbotMqttEntity
from .protocol import ProtocolError

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: SwitchbotMqttConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SwitchbotMqttSwitch(entry.runtime_data)])


class SwitchbotMqttSwitch(SwitchbotMqttEntity, SwitchEntity):
    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_name = None  # named like the device

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "switch")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.state.is_on if self.coordinator.data else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_switch(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_switch(False)

    async def _async_switch(self, on: bool) -> None:
        try:
            await self.coordinator.async_switch(on)
        except (PlugError, ProtocolError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="switch_failed",
                translation_placeholders={"error": str(err)},
            ) from err
