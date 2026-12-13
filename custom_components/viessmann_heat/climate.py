"""Climate platform for ViessmannHeat (供暖与生活热水控制)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry
from .const import MODE_SUMMER, MODE_WINTER


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat climate entities."""
    coordinator = entry.runtime_data
    entities: list[ClimateEntity] = []
    for pid, data in coordinator.data.items():
        entities.append(ViessmannBoilerClimate(coordinator, pid))
        if not data.get("isSingleHeating", False):
            entities.append(ViessmannDhwClimate(coordinator, pid))
    async_add_entities(entities)


class _ViessmannBaseClimate(ViessmannBaseEntity, ClimateEntity):
    """Shared base class for Viessmann climate entities."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 1.0
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)


class ViessmannBoilerClimate(_ViessmannBaseClimate):
    """Representation of Viessmann boiler space heating (冬季供暖)."""

    _attr_name = "供暖"
    _attr_translation_key = "heating"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_climate"

    @property
    def min_temp(self) -> float:
        return float(self.boiler_data.get("chMin") or 20.0)

    @property
    def max_temp(self) -> float:
        return float(self.boiler_data.get("chMax") or 82.0)

    @property
    def current_temperature(self) -> float | None:
        return self.boiler_data.get("chProbe")

    @property
    def target_temperature(self) -> float | None:
        return self.boiler_data.get("chSet")

    @property
    def hvac_mode(self) -> HVACMode:
        if self.boiler_data.get("mode") == MODE_SUMMER:
            return HVACMode.OFF
        return HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        if self.boiler_data.get("mode") == MODE_SUMMER:
            return HVACAction.OFF
        if self.boiler_data.get("burner") == 1 or self.boiler_data.get("fire") == 1:
            return HVACAction.HEATING
        return HVACAction.IDLE

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set heating target temperature."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        await self.coordinator.client.async_set_ch_temp(self._physics_id, float(temp))
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["chSet"] = float(round(temp))
            self.async_write_ha_state()
        self.schedule_delayed_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Switch between Winter (HEAT) and Summer (OFF heating)."""
        target_mode = MODE_SUMMER if hvac_mode == HVACMode.OFF else MODE_WINTER
        await self.coordinator.client.async_set_mode(self._physics_id, target_mode)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["mode"] = target_mode
            self.async_write_ha_state()
        self.schedule_delayed_refresh()


class ViessmannDhwClimate(_ViessmannBaseClimate):
    """Representation of Viessmann domestic hot water (生活热水)."""

    _attr_name = "生活热水"
    _attr_translation_key = "dhw"

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_dhw_climate"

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
    def hvac_mode(self) -> HVACMode:
        if self.boiler_data.get("dhwStat") == 0:
            return HVACMode.OFF
        return HVACMode.HEAT

    @property
    def hvac_action(self) -> HVACAction:
        if self.boiler_data.get("dhwStat") == 0:
            return HVACAction.OFF
        if self.boiler_data.get("burner") == 1 or self.boiler_data.get("fire") == 1:
            return HVACAction.HEATING
        return HVACAction.IDLE

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set domestic hot water target temperature."""
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        await self.coordinator.client.async_set_dhw_temp(self._physics_id, float(temp))
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["dhwSet"] = float(round(temp))
            self.async_write_ha_state()
        self.schedule_delayed_refresh()

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Enable or disable domestic hot water."""
        await self.async_set_dhw_enabled(hvac_mode != HVACMode.OFF)
