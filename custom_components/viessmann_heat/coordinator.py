"""DataUpdateCoordinator for ViessmannHeat."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ViessmannApiClient, ViessmannApiError, ViessmannAuthError
from .const import (
    BOILER_LIST_CACHE_SECONDS,
    DEFAULT_HOLD_MINUTES,
    DOMAIN,
    VERIFY_REFRESH_DELAY,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class _PendingOverride:
    """Tracks an optimistic field override awaiting cloud confirmation."""

    expected: Any
    expires_at: float
    stale_values: set[Any] = field(default_factory=set)


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


class ViessmannDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Coordinator to manage fetching Viessmann boiler data."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: ViessmannApiClient,
        scan_interval: int,
        hold_minutes: int = DEFAULT_HOLD_MINUTES,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self._hold_seconds: float = max(0, hold_minutes) * 60.0
        self._raw_cloud_data: dict[str, dict[str, Any]] = {}
        self._pending_overrides: dict[tuple[str, str], _PendingOverride] = {}
        self._cached_boilers: dict[str, dict[str, Any]] = {}
        self._boilers_cached_at: float = 0.0
        self._refresh_unsub: Callable[[], None] | None = None

    @callback
    def cancel_pending_refresh(self) -> None:
        """Cancel any scheduled debounced verification refresh."""
        if self._refresh_unsub is not None:
            self._refresh_unsub()
            self._refresh_unsub = None

    @callback
    def schedule_delayed_refresh(self, delay: float = VERIFY_REFRESH_DELAY) -> None:
        """Schedule a single debounced refresh after cloud state settles."""
        self.cancel_pending_refresh()

        @callback
        def _refresh_cb(_now) -> None:
            self._refresh_unsub = None
            self.hass.async_create_task(self.async_request_refresh())

        self._refresh_unsub = async_call_later(self.hass, delay, _refresh_cb)

    @callback
    def apply_optimistic_update(
        self, physics_id: str, updates: dict[str, Any]
    ) -> None:
        """Apply optimistic control state with baseline-aware hold and sync."""
        now = time.monotonic()
        raw_boiler = self._raw_cloud_data.get(physics_id, {})
        boiler = (self.data or {}).get(physics_id)

        for key_name, target_value in updates.items():
            if self._hold_seconds > 0:
                override_key = (physics_id, key_name)
                existing = self._pending_overrides.get(override_key)
                if existing is not None:
                    if existing.expected != target_value:
                        existing.stale_values.add(existing.expected)
                    existing.expected = target_value
                    existing.expires_at = now + self._hold_seconds
                else:
                    baseline = raw_boiler.get(key_name)
                    stale_values = {baseline} if baseline is not None else set()
                    self._pending_overrides[override_key] = _PendingOverride(
                        expected=target_value,
                        expires_at=now + self._hold_seconds,
                        stale_values=stale_values,
                    )

            if boiler is not None:
                boiler[key_name] = target_value

        if boiler is not None:
            self.async_update_listeners()
        self.schedule_delayed_refresh()

    def _reconcile_overrides(
        self, results: dict[str, dict[str, Any]], now: float
    ) -> None:
        """Merge polled cloud data with pending baseline-aware overrides."""
        self._raw_cloud_data = {pid: dict(data) for pid, data in results.items()}

        for (pid, key_name), override in list(self._pending_overrides.items()):
            if pid not in results:
                self._pending_overrides.pop((pid, key_name), None)
                continue

            cloud_val = results[pid].get(key_name)
            if cloud_val == override.expected:
                self._pending_overrides.pop((pid, key_name), None)
            elif now >= override.expires_at:
                _LOGGER.debug(
                    "Optimistic hold expired for %s.%s (cloud=%s, expected=%s)",
                    pid,
                    key_name,
                    cloud_val,
                    override.expected,
                )
                self._pending_overrides.pop((pid, key_name), None)
            elif cloud_val is None or cloud_val in override.stale_values:
                results[pid][key_name] = override.expected
            else:
                # Cloud value changed to a new non-stale value (e.g. manual panel change)
                self._pending_overrides.pop((pid, key_name), None)

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch latest device list, detail, and live status for every boiler."""
        try:
            now = time.monotonic()
            if (
                not self._cached_boilers
                or (now - self._boilers_cached_at) >= BOILER_LIST_CACHE_SECONDS
            ):
                self._cached_boilers = await self.client.async_get_all_boilers()
                self._boilers_cached_at = now
            boilers = self._cached_boilers
            results: dict[str, dict[str, Any]] = {}

            for pid, base_info in boilers.items():
                detail, status = await asyncio.gather(
                    self.client.async_get_device_detail(pid),
                    self.client.async_get_scan_status(pid),
                )
                req = detail.get("boilerRequestData") or {}

                results[pid] = {
                    "physicsId": pid,
                    "boilerSerial": (
                        status.get("boilerSerial")
                        or detail.get("boilerSerial")
                        or base_info.get("boilerSerial")
                    ),
                    "boilerAlias": (
                        status.get("boilerAlias")
                        or detail.get("boilerAlias")
                        or base_info.get("boilerAlias")
                        or "菲斯曼壁挂炉"
                    ),
                    "modeName": status.get("modeName") or detail.get("modeName"),
                    "firmwareVersion": (
                        status.get("firmwareVersion") or detail.get("firmwareVersion")
                    ),
                    "wifiFirmwareVersion": (
                        status.get("wifiFirmwareVersion")
                        or detail.get("wifiFirmwareVersion")
                    ),
                    "sysPattern": (
                        status.get("sysPattern")
                        or detail.get("sysPattern")
                        or base_info.get("sysPattern")
                    ),
                    "isSingleHeating": bool(
                        status.get(
                            "isSingleHeating",
                            detail.get(
                                "isSingleHeating",
                                base_info.get("isSingleHeating", False),
                            ),
                        )
                    ),
                    "runningStatus": _to_int(
                        status.get(
                            "runningStatus",
                            detail.get(
                                "runningStatus", base_info.get("runningStatus")
                            ),
                        )
                    ),
                    "faultStatus": _to_int(
                        base_info.get("faultStatus", detail.get("faultStatus"))
                    ),
                    "mode": _to_int(
                        req.get("mode", base_info.get("boilerMode"))
                    ),
                    "newDeviceMode": _to_int(
                        req.get("newDeviceMode", base_info.get("newDeviceMode"))
                    ),
                    "chProbe": _to_float(
                        status.get("chProbe", base_info.get("chProbe"))
                    ),
                    "dhwProbe": _to_float(status.get("dhwProbe")),
                    "sysWaterPressure": _to_float(status.get("sysWaterPressure")),
                    "chSet": _to_float(req.get("chSet", base_info.get("chSet"))),
                    "chMin": _to_float(req.get("chMin")) or 20.0,
                    "chMax": _to_float(req.get("chMax")) or 82.0,
                    "dhwSet": _to_float(
                        req.get(
                            "dhwSet",
                            status.get("dhwSet", base_info.get("dhwSet")),
                        )
                    ),
                    "dhwMinSet": _to_float(req.get("dhwMinSet")) or 30.0,
                    "dhwMaxSet": _to_float(req.get("dhwMaxSet")) or 60.0,
                    "dhwStat": _to_int(
                        req.get(
                            "dhwStat",
                            detail.get("dhwStatus", base_info.get("dhwStat")),
                        )
                    ),
                    "fire": _to_int(status.get("fire")),
                    "burner": _to_int(
                        status.get("burner", base_info.get("burner"))
                    ),
                    "isComfort": _to_int(req.get("isComfort")),
                    "floorHeating": _to_int(detail.get("floorHeating")),
                    "haveCylinder": _to_int(
                        detail.get("haveCylinder", base_info.get("haveCylinder"))
                    ),
                    "circutOneStatus": _to_int(detail.get("circutOneStatus")),
                    "circutTwoStatus": _to_int(detail.get("circutTwoStatus")),
                }

            self._reconcile_overrides(results, time.monotonic())
            return results
        except ViessmannAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ViessmannApiError as err:
            raise UpdateFailed(str(err)) from err
