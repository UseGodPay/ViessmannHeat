"""DataUpdateCoordinator for ViessmannHeat."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ViessmannApiClient, ViessmannApiError, ViessmannAuthError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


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
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch latest device list, detail, and live status for every boiler."""
        try:
            boilers = await self.client.async_get_all_boilers()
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

            return results
        except ViessmannAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ViessmannApiError as err:
            raise UpdateFailed(str(err)) from err
