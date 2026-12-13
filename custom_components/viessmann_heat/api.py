"""API client for Viessmann China (菲斯曼互联)."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import BASE_URL, INNER_KEY, MODE_DHW_OFF, MODE_SUMMER, MODE_WINTER, USER_AGENT

_LOGGER = logging.getLogger(__name__)


class ViessmannApiError(Exception):
    """Base exception for Viessmann API errors."""


class ViessmannAuthError(ViessmannApiError):
    """Authentication error."""


class ViessmannApiClient:
    """Async API client for api.viessmann.cn."""

    def __init__(
        self,
        session: ClientSession,
        phone: str,
        password: str,
    ) -> None:
        self._session = session
        self._phone = phone
        self._password = password
        self._access_token: str | None = None
        self._token_exp: float = 0
        self._user_id: int | None = None
        self._login_lock = asyncio.Lock()

    @property
    def user_id(self) -> int | None:
        """Return authenticated user ID."""
        return self._user_id

    @staticmethod
    def _parse_jwt_exp(token: str) -> float:
        """Extract expiration timestamp from JWT without external libraries."""
        try:
            parts = token.split(".")
            if len(parts) < 2:
                return 0
            payload_b64 = parts[1]
            padding = "=" * (-len(payload_b64) % 4)
            payload_bytes = base64.urlsafe_b64decode(payload_b64 + padding)
            payload = json.loads(payload_bytes.decode("utf-8"))
            return float(payload.get("exp", 0))
        except Exception:  # noqa: BLE001
            return 0

    def _is_token_valid(self) -> bool:
        """Check whether access token exists and has at least 5 minutes left."""
        if not self._access_token:
            return False
        if self._token_exp and time.time() >= (self._token_exp - 300):
            return False
        return True

    async def async_login(self) -> str:
        """Authenticate and obtain access_token and user_id."""
        async with self._login_lock:
            url = f"{BASE_URL}/idass/user/login"
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Accept-Language": "zh-Hans;q=1",
                "innerKey": INNER_KEY,
                "User-Agent": USER_AGENT,
            }
            payload = {
                "phone": self._phone,
                "password": self._password,
            }

            try:
                async with self._session.post(
                    url, headers=headers, json=payload, timeout=20
                ) as resp:
                    data = await resp.json(content_type=None)
            except (ClientError, TimeoutError, json.JSONDecodeError) as err:
                raise ViessmannApiError(f"Login network error: {err}") from err

            if data.get("code") != 0:
                raise ViessmannAuthError(data.get("msg") or "Login failed")

            inner_data = data.get("data") or {}
            if inner_data.get("statusCode") not in (200, None):
                raise ViessmannAuthError(
                    inner_data.get("message") or data.get("msg") or "Auth failed"
                )

            token_data = inner_data.get("data") or {}
            token = token_data.get("access_token")
            if not token:
                raise ViessmannAuthError("Missing access_token in login response")

            self._access_token = token
            self._token_exp = self._parse_jwt_exp(token)
            await self._async_fetch_user_info()
            return token

    async def _async_fetch_user_info(self) -> None:
        """Fetch user info to get numeric userId."""
        if not self._access_token:
            raise ViessmannAuthError("No access token available")

        url = f"{BASE_URL}/idass/user/info"
        headers = {
            "Accept": "*/*",
            "Accept-Language": "zh-Hans;q=1",
            "authToken": self._access_token,
            "innerKey": INNER_KEY,
            "User-Agent": USER_AGENT,
        }
        params = {"authToken": self._access_token}

        try:
            async with self._session.get(
                url, headers=headers, params=params, timeout=20
            ) as resp:
                data = await resp.json(content_type=None)
        except (ClientError, TimeoutError, json.JSONDecodeError) as err:
            raise ViessmannApiError(f"User info network error: {err}") from err

        if data.get("code") != 0:
            raise ViessmannAuthError(data.get("msg") or "Failed to fetch user info")

        user_data = data.get("data") or {}
        if user_data.get("userId") is not None:
            self._user_id = int(user_data["userId"])

    async def _async_request(
        self,
        path: str,
        form_data: dict[str, Any] | None = None,
        retry_auth: bool = True,
    ) -> dict[str, Any]:
        """Make authenticated POST form request to Viessmann API."""
        if not self._is_token_valid():
            await self.async_login()

        assert self._access_token is not None
        url = f"{BASE_URL}{path}"
        headers = {
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Accept": "*/*",
            "Accept-Language": "zh-Hans;q=1",
            "User-Agent": USER_AGENT,
            "Authorization": self._access_token,
        }

        try:
            async with self._session.post(
                url, headers=headers, data=form_data or {}, timeout=20
            ) as resp:
                if resp.status in (401, 403):
                    if retry_auth:
                        self._access_token = None
                        await self.async_login()
                        return await self._async_request(path, form_data, retry_auth=False)
                    raise ViessmannAuthError(f"HTTP {resp.status} unauthorized")

                data = await resp.json(content_type=None)
        except (ClientError, TimeoutError, json.JSONDecodeError) as err:
            raise ViessmannApiError(f"Request {path} failed: {err}") from err

        code = data.get("code")
        if code != 0:
            msg = str(data.get("msg") or data.get("message") or "Unknown API error")
            if retry_auth and (
                code in (401, 403)
                or any(k in msg.lower() for k in ("token", "auth", "登录", "过期", "认证"))
            ):
                self._access_token = None
                await self.async_login()
                return await self._async_request(path, form_data, retry_auth=False)
            raise ViessmannApiError(f"API error on {path} (code={code}): {msg}")

        return data

    async def async_get_shared_boilers(self) -> list[dict[str, Any]]:
        """Get boilers shared with the current account."""
        resp = await self._async_request("/device/share/sharedList")
        return list((resp.get("data") or {}).get("boilerInfos") or [])

    async def async_get_family_list(self) -> list[dict[str, Any]]:
        """Get family list for the current user."""
        if self._user_id is None:
            await self.async_login()
        if self._user_id is None:
            return []
        resp = await self._async_request(
            "/api/family/list", {"userId": str(self._user_id)}
        )
        return list(resp.get("data") or [])

    async def async_get_family_devices(self, family_id: int) -> list[dict[str, Any]]:
        """Get boilers belonging to a family."""
        resp = await self._async_request(
            "/api/home/familyDevices/v2", {"familyId": str(family_id)}
        )
        data = resp.get("data") or {}
        boilers: list[dict[str, Any]] = []

        default_room = data.get("defaultRoom") or {}
        boilers.extend(default_room.get("boilerInfos") or [])

        for room in data.get("roomDeviceInfos") or []:
            if isinstance(room, dict):
                boilers.extend(room.get("boilerInfos") or [])

        return boilers

    async def async_get_all_boilers(self) -> dict[str, dict[str, Any]]:
        """Discover all owned and shared boilers keyed by physicsId."""
        boilers_by_id: dict[str, dict[str, Any]] = {}

        try:
            families = await self.async_get_family_list()
            for family in families:
                fid = family.get("familyId")
                if fid is None:
                    continue
                for boiler in await self.async_get_family_devices(int(fid)):
                    pid = str(boiler.get("physicsId") or "")
                    if pid:
                        boilers_by_id[pid] = boiler
        except ViessmannApiError as err:
            _LOGGER.debug("Failed fetching family devices: %s", err)

        for boiler in await self.async_get_shared_boilers():
            pid = str(boiler.get("physicsId") or "")
            if pid:
                existing = boilers_by_id.get(pid, {})
                existing.update(boiler)
                boilers_by_id[pid] = existing

        return boilers_by_id

    async def async_get_device_detail(self, physics_id: str) -> dict[str, Any]:
        """Get detailed configuration and request parameters of a boiler."""
        resp = await self._async_request(
            "/api/device/detail", {"physicsId": physics_id}
        )
        items = resp.get("data") or []
        if isinstance(items, list) and items:
            return dict(items[0])
        return {}

    async def async_get_scan_status(self, physics_id: str) -> dict[str, Any]:
        """Get real-time probe temperatures, flame, burner, and water pressure."""
        resp = await self._async_request(
            "/api/device/scanStatus", {"physicsId": physics_id}
        )
        items = resp.get("data") or []
        if isinstance(items, list) and items:
            return dict(items[0])
        return {}

    async def async_set_ch_temp(self, physics_id: str, temp: float) -> dict[str, Any]:
        """Set heating target temperature."""
        return await self._async_request(
            "/api/3/sendToDevice/setChsetTemp",
            {"physicsIds": physics_id, "temp": str(int(round(temp)))},
        )

    async def async_set_dhw_temp(self, physics_id: str, temp: float) -> dict[str, Any]:
        """Set domestic hot water target temperature."""
        return await self._async_request(
            "/api/3/sendToDevice/setDhwTemp",
            {"physicsIds": physics_id, "temp": str(int(round(temp)))},
        )

    async def async_set_mode(self, physics_id: str, mode: int) -> dict[str, Any]:
        """Set boiler mode (15=Summer/DHW only, 20=Winter/Heating+DHW, 25=DHW off)."""
        return await self._async_request(
            "/api/3/sendToDevice/setMode",
            {"mode": str(int(mode)), "physicsIds": physics_id},
        )

    async def async_set_dhw_enabled(
        self, physics_id: str, enabled: bool, current_mode: int | None = None
    ) -> dict[str, Any]:
        """Enable or disable domestic hot water via setMode."""
        if not enabled:
            target_mode = MODE_DHW_OFF
        elif current_mode == MODE_SUMMER:
            target_mode = MODE_SUMMER
        else:
            target_mode = MODE_WINTER
        return await self.async_set_mode(physics_id, target_mode)
