"""The ViessmannHeat integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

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

type ViessmannConfigEntry = ConfigEntry[ViessmannDataUpdateCoordinator]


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

    def schedule_delayed_refresh(self, delay: float = 5.0) -> None:
        """Schedule a coordinator refresh after cloud state settles."""

        @callback
        def _refresh_cb(_now) -> None:
            self.hass.async_create_task(self.coordinator.async_request_refresh())

        async_call_later(self.hass, delay, _refresh_cb)
