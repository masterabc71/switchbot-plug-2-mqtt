"""Messwerte des Plugs."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SwitchbotMqttConfigEntry, SwitchbotMqttCoordinator
from .entity import SwitchbotMqttEntity
from .protocol import PlugMeasurement

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PlugSensorDescription(SensorEntityDescription):
    value: Callable[[PlugMeasurement], float]


SENSORS = (
    PlugSensorDescription(
        key="power",
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=1,
        value=lambda m: m.power,
    ),
    PlugSensorDescription(
        key="voltage",
        translation_key="voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        value=lambda m: m.voltage,
    ),
    PlugSensorDescription(
        key="current",
        translation_key="current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=3,
        value=lambda m: m.current,
    ),
    PlugSensorDescription(
        # Faellt einmal am Tag auf 0 (Mitternacht UTC); total_increasing erkennt das als neuen Zyklus.
        key="energy_today",
        translation_key="energy_today",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        value=lambda m: m.energy_today,
    ),
    PlugSensorDescription(
        key="energy_yesterday",
        translation_key="energy_yesterday",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda m: m.energy_yesterday,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: SwitchbotMqttConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(PlugSensor(entry.runtime_data, d) for d in SENSORS)


class PlugSensor(SwitchbotMqttEntity, SensorEntity):
    entity_description: PlugSensorDescription

    def __init__(self, coordinator: SwitchbotMqttCoordinator, description: PlugSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        return self.entity_description.value(data.measurement) if data else None
