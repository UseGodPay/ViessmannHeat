"""Sensor platform for ViessmannHeat."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfPressure, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry
from .const import MODE_NAMES


@dataclass(frozen=True, kw_only=True)
class ViessmannSensorDescription(SensorEntityDescription):
    """Describe a ViessmannHeat sensor."""

    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[ViessmannSensorDescription, ...] = (
    ViessmannSensorDescription(
        key="chProbe",
        name="供暖热水实际温度",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:thermometer",
        value_fn=lambda d: d.get("chProbe"),
    ),
    ViessmannSensorDescription(
        key="dhwProbe",
        name="生活热水实际温度",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        icon="mdi:water-thermometer",
        value_fn=lambda d: d.get("dhwProbe"),
    ),
    ViessmannSensorDescription(
        key="sysWaterPressure",
        name="系统水压",
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
        icon="mdi:gauge",
        value_fn=lambda d: d.get("sysWaterPressure"),
    ),
    ViessmannSensorDescription(
        key="mode",
        name="当前模式",
        icon="mdi:state-machine",
        value_fn=lambda d: MODE_NAMES.get(
            d.get("mode"), f"模式 {d.get('mode')}" if d.get("mode") is not None else None
        ),
    ),
    ViessmannSensorDescription(
        key="sysPattern",
        name="系统运行方式",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:cog-outline",
        value_fn=lambda d: d.get("sysPattern"),
    ),
    ViessmannSensorDescription(
        key="faultStatus",
        name="故障代码",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:alert-circle-outline",
        value_fn=lambda d: d.get("faultStatus"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat sensor entities."""
    coordinator = entry.runtime_data
    entities: list[ViessmannSensor] = []
    for pid, data in coordinator.data.items():
        for description in SENSORS:
            if description.key == "dhwProbe" and data.get("isSingleHeating", False):
                continue
            entities.append(ViessmannSensor(coordinator, pid, description))
    async_add_entities(entities)


class ViessmannSensor(ViessmannBaseEntity, SensorEntity):
    """Representation of a ViessmannHeat sensor."""

    entity_description: ViessmannSensorDescription

    def __init__(
        self,
        coordinator,
        physics_id: str,
        description: ViessmannSensorDescription,
    ) -> None:
        super().__init__(coordinator, physics_id)
        self.entity_description = description
        self._attr_unique_id = f"{physics_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.boiler_data)
