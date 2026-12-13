"""The ViessmannHeat integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .api import ViessmannApiClient
from .const import (
    CONF_PASSWORD,
    CONF_PHONE,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PLATFORMS,
)
from .coordinator import ViessmannDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

type ViessmannConfigEntry = ConfigEntry[ViessmannDataUpdateCoordinator]

_OBSOLETE_ENTITIES: tuple[tuple[str, str], ...] = (
    ("binary_sensor", "_dhwStat"),
    ("water_heater", "_water_heater"),
)

_RENAMED_ENTITIES: tuple[tuple[str, str, str, str], ...] = (
    ("sensor", "_chProbe", "供暖出水温度", "供暖热水实际温度"),
    ("sensor", "_dhwProbe", "生活热水温度", "生活热水实际温度"),
    ("binary_sensor", "_floorHeating", "地暖模式", "地暖模式控制"),
    ("binary_sensor", "_isComfort", "舒适模式", "节能模式"),
)


@callback
def _async_migrate_entities(hass: HomeAssistant, entry: ViessmannConfigEntry) -> None:
    """Sync renamed entity_ids and remove obsolete entities from the registry."""
    ent_reg = er.async_get(hass)
    for ent_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if any(
            ent_entry.domain == domain and ent_entry.unique_id.endswith(suffix)
            for domain, suffix in _OBSOLETE_ENTITIES
        ):
            ent_reg.async_remove(ent_entry.entity_id)
            continue

        for domain, suffix, old_name, new_name in _RENAMED_ENTITIES:
            if ent_entry.domain != domain or not ent_entry.unique_id.endswith(suffix):
                continue
            old_slug = slugify(old_name)
            new_slug = slugify(new_name)
            if not old_slug or not new_slug or old_slug == new_slug:
                break

            target_entity_id: str | None = None
            if ent_entry.entity_id.endswith(f"_{old_slug}"):
                prefix = ent_entry.entity_id[: -len(old_slug)]
                target_entity_id = f"{prefix}{new_slug}"
            elif ent_entry.entity_id == f"{domain}.{old_slug}":
                target_entity_id = f"{domain}.{new_slug}"

            if (
                target_entity_id
                and target_entity_id != ent_entry.entity_id
                and ent_reg.async_get(target_entity_id) is None
            ):
                try:
                    ent_reg.async_update_entity(
                        ent_entry.entity_id, new_entity_id=target_entity_id
                    )
                except ValueError as err:
                    _LOGGER.warning(
                        "Failed to rename entity %s to %s: %s",
                        ent_entry.entity_id,
                        target_entity_id,
                        err,
                    )
            break


async def async_setup_entry(hass: HomeAssistant, entry: ViessmannConfigEntry) -> bool:
    """Set up ViessmannHeat from a config entry."""
    session = async_get_clientsession(hass)
    client = ViessmannApiClient(
        session=session,
        phone=entry.data[CONF_PHONE],
        password=entry.data[CONF_PASSWORD],
    )

    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    coordinator = ViessmannDataUpdateCoordinator(hass, client, scan_interval)
    await coordinator.async_config_entry_first_refresh()

    _async_migrate_entities(hass, entry)

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ViessmannConfigEntry) -> None:
    """Reload integration when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ViessmannConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


class ViessmannBaseEntity(CoordinatorEntity[ViessmannDataUpdateCoordinator]):
    """Base entity for ViessmannHeat devices."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ViessmannDataUpdateCoordinator,
        physics_id: str,
    ) -> None:
        super().__init__(coordinator)
        self._physics_id = physics_id

    @property
    def boiler_data(self) -> dict:
        """Return latest data dict for this boiler."""
        return (self.coordinator.data or {}).get(self._physics_id, {})

    @property
    def available(self) -> bool:
        """Return True if coordinator succeeded and device exists."""
        return super().available and self._physics_id in (self.coordinator.data or {})

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info to group all entities under one boiler device."""
        data = self.boiler_data
        return DeviceInfo(
            identifiers={(DOMAIN, self._physics_id)},
            name=data.get("boilerAlias") or "菲斯曼壁挂炉",
            manufacturer="Viessmann (菲斯曼)",
            model=data.get("modeName") or "国产壁挂炉",
            serial_number=data.get("boilerSerial"),
            sw_version=data.get("firmwareVersion"),
        )

    async def async_set_dhw_enabled(self, enabled: bool) -> None:
        """Enable or disable domestic hot water and notify listeners."""
        current_mode = self.boiler_data.get("mode")
        await self.coordinator.client.async_set_dhw_enabled(
            self._physics_id, enabled, current_mode
        )
        if self._physics_id in self.coordinator.data:
            self.coordinator.data[self._physics_id]["dhwStat"] = 1 if enabled else 0
            self.coordinator.async_update_listeners()
        self.schedule_delayed_refresh()

    def schedule_delayed_refresh(self, delay: float = 5.0) -> None:
        """Schedule a coordinator refresh after cloud state settles."""

        @callback
        def _refresh_cb(_now) -> None:
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, delay, _refresh_cb)
