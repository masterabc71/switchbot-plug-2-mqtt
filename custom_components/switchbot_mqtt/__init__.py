"""SwitchBot Plug Mini (EU) via a self-hosted MQTT broker, without the SwitchBot cloud."""
from __future__ import annotations

from homeassistant.components import mqtt
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .client import PlugClient
from .const import CONF_DEVICE_ID, CONF_MAC
from .coordinator import SwitchbotMqttConfigEntry, SwitchbotMqttCoordinator

PLATFORMS = [Platform.SELECT, Platform.SENSOR, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: SwitchbotMqttConfigEntry) -> bool:
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT is not available")
    client = PlugClient(hass, entry.data[CONF_MAC], entry.data[CONF_DEVICE_ID])
    await client.async_start()
    entry.async_on_unload(client.async_stop)
    coordinator = SwitchbotMqttCoordinator(hass, entry, client)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    # Not awaited: a slow or unplugged plug must not delay the start of Home Assistant.
    # Its entities stay unavailable until it answers.
    entry.async_create_background_task(hass, coordinator.async_refresh(), f"{entry.title} first refresh")
    return True


async def _async_options_updated(hass: HomeAssistant, entry: SwitchbotMqttConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SwitchbotMqttConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
