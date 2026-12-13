"""Switch platform for ViessmannHeat."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry
from .const import MODE_SUMMER, MODE_WINTER


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat switch entities."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for pid, data in coordinator.data.items():
        entities.append(ViessmannHeatingSwitch(coordinator, pid))
        if not data.get("isSingleHeating", False):
            entities.append(ViessmannDhwSwitch(coordinator, pid))
    async_add_entities(entities)


class ViessmannHeatingSwitch(ViessmannBaseEntity, SwitchEntity):
    """Heating switch (ON=冬季模式, OFF=夏季模式)."""

    _attr_name = "供暖开关"
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_heating_switch"

    @property
    def is_on(self) -> bool | None:
        mode = self.boiler_data.get("mode")
        if mode is None:
            return None
        return mode == MODE_WINTER

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.client.async_set_mode(self._physics_id, MODE_WINTER)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["mode"] = MODE_WINTER
            self.async_write_ha_state()
        self.schedule_delayed_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.client.async_set_mode(self._physics_id, MODE_SUMMER)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["mode"] = MODE_SUMMER
            self.async_write_ha_state()
        self.schedule_delayed_refresh()


class ViessmannDhwSwitch(ViessmannBaseEntity, SwitchEntity):
    """Domestic hot water switch (ON=开启热水, OFF=关闭热水)."""

    _attr_name = "生活热水开关"
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:water-boiler"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_dhw_switch"

    @property
    def is_on(self) -> bool | None:
        dhw_stat = self.boiler_data.get("dhwStat")
        if dhw_stat is None:
            return None
        return dhw_stat != 0

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.async_set_dhw_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_set_dhw_enabled(False)
