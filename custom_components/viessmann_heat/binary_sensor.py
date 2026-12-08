"""Binary sensor platform for ViessmannHeat."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry


@dataclass(frozen=True, kw_only=True)
class ViessmannBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a ViessmannHeat binary sensor."""

    value_fn: Callable[[dict[str, Any]], bool | None]


BINARY_SENSORS: tuple[ViessmannBinarySensorDescription, ...] = (
    ViessmannBinarySensorDescription(
        key="fire",
        name="火焰状态",
        device_class=BinarySensorDeviceClass.HEAT,
        icon="mdi:fire",
        value_fn=lambda d: None if d.get("fire") is None else d.get("fire") == 1,
    ),
    ViessmannBinarySensorDescription(
        key="burner",
        name="燃烧器状态",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:fireplace",
        value_fn=lambda d: None if d.get("burner") is None else d.get("burner") == 1,
    ),
    ViessmannBinarySensorDescription(
        key="runningStatus",
        name="设备在线",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: (
            None if d.get("runningStatus") is None else d.get("runningStatus") == 1
        ),
    ),
    ViessmannBinarySensorDescription(
        key="faultProblem",
        name="故障告警",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda d: (
            None if d.get("faultStatus") is None else d.get("faultStatus") != 0
        ),
    ),
    ViessmannBinarySensorDescription(
        key="dhwStat",
        name="热水功能状态",
        icon="mdi:water-boiler",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: None if d.get("dhwStat") is None else d.get("dhwStat") == 1,
    ),
    ViessmannBinarySensorDescription(
        key="isComfort",
        name="舒适模式",
        icon="mdi:sofa",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: (
            None if d.get("isComfort") is None else d.get("isComfort") == 1
        ),
    ),
    ViessmannBinarySensorDescription(
        key="floorHeating",
        name="地暖模式",
        icon="mdi:heating-coil",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: (
            None if d.get("floorHeating") is None else d.get("floorHeating") == 1
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat binary sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        ViessmannBinarySensor(coordinator, pid, description)
        for pid in coordinator.data
        for description in BINARY_SENSORS
    )


class ViessmannBinarySensor(ViessmannBaseEntity, BinarySensorEntity):
    """Representation of a ViessmannHeat binary sensor."""

    entity_description: ViessmannBinarySensorDescription

    def __init__(
        self,
        coordinator,
        physics_id: str,
        description: ViessmannBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, physics_id)
        self.entity_description = description
        self._attr_unique_id = f"{physics_id}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.boiler_data)
