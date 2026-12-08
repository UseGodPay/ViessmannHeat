"""Number platform for ViessmannHeat."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat number entities."""
    coordinator = entry.runtime_data
    entities: list[NumberEntity] = []
    for pid, data in coordinator.data.items():
        entities.append(ViessmannChTargetNumber(coordinator, pid))
        if not data.get("isSingleHeating", False):
            entities.append(ViessmannDhwTargetNumber(coordinator, pid))
    async_add_entities(entities)


class ViessmannChTargetNumber(ViessmannBaseEntity, NumberEntity):
    """Number entity for heating target temperature."""

    _attr_name = "供暖设定温度"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 1.0
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_ch_set"

    @property
    def native_min_value(self) -> float:
        return float(self.boiler_data.get("chMin") or 20.0)

    @property
    def native_max_value(self) -> float:
        return float(self.boiler_data.get("chMax") or 82.0)

    @property
    def native_value(self) -> float | None:
        return self.boiler_data.get("chSet")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.client.async_set_ch_temp(self._physics_id, value)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["chSet"] = float(round(value))
            self.async_write_ha_state()
        self.schedule_delayed_refresh()


class ViessmannDhwTargetNumber(ViessmannBaseEntity, NumberEntity):
    """Number entity for DHW target temperature."""

    _attr_name = "热水设定温度"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 1.0
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:water-thermometer"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_dhw_set"

    @property
    def native_min_value(self) -> float:
        return float(self.boiler_data.get("dhwMinSet") or 30.0)

    @property
    def native_max_value(self) -> float:
        return float(self.boiler_data.get("dhwMaxSet") or 60.0)

    @property
    def native_value(self) -> float | None:
        return self.boiler_data.get("dhwSet")

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.client.async_set_dhw_temp(self._physics_id, value)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["dhwSet"] = float(round(value))
            self.async_write_ha_state()
        self.schedule_delayed_refresh()
