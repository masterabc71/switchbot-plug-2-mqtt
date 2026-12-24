"""Einstellungen im Plug: Wiedereinschaltverhalten und LED."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .client import PlugError
from .const import DOMAIN
from .coordinator import SwitchbotMqttConfigEntry, SwitchbotMqttCoordinator
from .entity import SwitchbotMqttEntity
from .protocol import LED_MODES, POWER_ON_MODES, ProtocolError

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: SwitchbotMqttConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PowerOnSelect(entry.runtime_data), LedSelect(entry.runtime_data)])


class PowerOnSelect(SwitchbotMqttEntity, SelectEntity):
    _attr_translation_key = "power_on_behavior"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(POWER_ON_MODES.values())

    def __init__(self, coordinator: SwitchbotMqttCoordinator) -> None:
        super().__init__(coordinator, "power_on_behavior")

    @property
    def current_option(self) -> str | None:
        return self.coordinator.data.power_on if self.coordinator.data else None

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.async_set_power_on(option)
        except (PlugError, ProtocolError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="power_on_failed",
                translation_placeholders={"error": str(err)},
            ) from err


class LedSelect(SwitchbotMqttEntity, SelectEntity):
    """LED-Verhalten, wird im Plug gespeichert."""

    _attr_translation_key = "led"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(LED_MODES.values())

    def __init__(self, coordinator: SwitchbotMqttCoordinator) -> None:
        super().__init__(coordinator, "led")

    @property
    def current_option(self) -> str | None:
        return self.coordinator.data.led if self.coordinator.data else None

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.async_set_led(option)
        except (PlugError, ProtocolError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="led_failed",
                translation_placeholders={"error": str(err)},
            ) from err
