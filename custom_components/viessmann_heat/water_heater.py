"""Water heater platform for ViessmannHeat (生活热水控制)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import (
    STATE_GAS,
    STATE_OFF,
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat water heater entities for dual-purpose boilers."""
    coordinator = entry.runtime_data
    async_add_entities(
        ViessmannWaterHeater(coordinator, pid)
        for pid, data in coordinator.data.items()
        if not data.get("isSingleHeating", False)
    )


class ViessmannWaterHeater(ViessmannBaseEntity, WaterHeaterEntity):
    """Representation of Viessmann domestic hot water (active in both Summer & Winter)."""

    _attr_name = "生活热水"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_operation_list = [STATE_GAS]
    _attr_supported_features = WaterHeaterEntityFeature.TARGET_TEMPERATURE

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_water_heater"

    @property
    def min_temp(self) -> float:
        return float(self.boiler_data.get("dhwMinSet") or 30.0)

    @property
    def max_temp(self) -> float:
        return float(self.boiler_data.get("dhwMaxSet") or 60.0)

    @property
    def current_temperature(self) -> float | None:
        return self.boiler_data.get("dhwProbe")

    @property
    def target_temperature(self) -> float | None:
        return self.boiler_data.get("dhwSet")

    @property
    def current_operation(self) -> str:
        if self.boiler_data.get("dhwStat") == 0:
            return STATE_OFF
        return STATE_GAS

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set DHW target temperature."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        await self.coordinator.client.async_set_dhw_temp(self._physics_id, float(temp))
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["dhwSet"] = float(round(temp))
            self.async_write_ha_state()
        self.schedule_delayed_refresh()
