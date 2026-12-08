"""Select platform for ViessmannHeat (夏季模式 / 冬季模式)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ViessmannBaseEntity, ViessmannConfigEntry
from .const import MODE_NAMES, MODE_SUMMER, MODE_WINTER

OPTION_TO_MODE = {
    MODE_NAMES[MODE_SUMMER]: MODE_SUMMER,
    MODE_NAMES[MODE_WINTER]: MODE_WINTER,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ViessmannConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up ViessmannHeat select entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        ViessmannModeSelect(coordinator, pid)
        for pid in coordinator.data
    )


class ViessmannModeSelect(ViessmannBaseEntity, SelectEntity):
    """Select entity for switching between Summer and Winter modes."""

    _attr_name = "工作模式"
    _attr_icon = "mdi:sun-snowflake-variant"
    _attr_options = [MODE_NAMES[MODE_SUMMER], MODE_NAMES[MODE_WINTER]]

    def __init__(self, coordinator, physics_id: str) -> None:
        super().__init__(coordinator, physics_id)
        self._attr_unique_id = f"{physics_id}_mode_select"

    @property
    def current_option(self) -> str | None:
        mode = self.boiler_data.get("mode")
        return MODE_NAMES.get(mode)

    async def async_select_option(self, option: str) -> None:
        """Change boiler operating mode."""
        target_mode = OPTION_TO_MODE.get(option)
        if target_mode is None:
            return
        await self.coordinator.client.async_set_mode(self._physics_id, target_mode)
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["mode"] = target_mode
            self.async_write_ha_state()
        self.schedule_delayed_refresh()
