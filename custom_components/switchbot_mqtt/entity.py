"""Gemeinsame Basis fuer Schalter und Sensoren."""
from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SwitchbotMqttCoordinator
from .protocol import format_mac


class SwitchbotMqttEntity(CoordinatorEntity[SwitchbotMqttCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: SwitchbotMqttCoordinator, key: str) -> None:
        super().__init__(coordinator)
        mac = coordinator.client.mac
        self._attr_unique_id = f"{mac}_{key}"
        firmware = coordinator.data.state.firmware if coordinator.data else None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, mac)},
            connections={(CONNECTION_BLUETOOTH, format_mac(mac))},
            manufacturer="SwitchBot",
            model="Plug Mini (EU)",
            model_id="W7732300",
            name=coordinator.config_entry.title,
            sw_version=f"{firmware:.1f}" if firmware is not None else None,
        )
