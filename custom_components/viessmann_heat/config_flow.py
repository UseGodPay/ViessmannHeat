"""Config flow for ViessmannHeat integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ViessmannApiClient, ViessmannApiError, ViessmannAuthError
from .const import (
    CONF_HOLD_MINUTES,
    CONF_PASSWORD,
    CONF_PHONE,
    CONF_SCAN_INTERVAL,
    DEFAULT_HOLD_MINUTES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_HOLD_MINUTES,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class ViessmannHeatConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ViessmannHeat."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            phone = user_input[CONF_PHONE].strip()
            password = user_input[CONF_PASSWORD]

            await self.async_set_unique_id(phone)
            self._abort_if_unique_id_configured()

            session = async_get_clientsession(self.hass)
            client = ViessmannApiClient(session, phone, password)

            try:
                await client.async_login()
            except ViessmannAuthError:
                errors["base"] = "invalid_auth"
            except ViessmannApiError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected exception during login")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=f"Viessmann ({phone})",
                    data={
                        CONF_PHONE: phone,
                        CONF_PASSWORD: password,
                    },
                )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_PHONE): str,
                vol.Required(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when password changes."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm re-authentication."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        phone = reauth_entry.data[CONF_PHONE]

        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            session = async_get_clientsession(self.hass)
            client = ViessmannApiClient(session, phone, password)

            try:
                await client.async_login()
            except ViessmannAuthError:
                errors["base"] = "invalid_auth"
            except ViessmannApiError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_PASSWORD: password},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"phone": phone},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return options flow."""
        return ViessmannHeatOptionsFlow()


class ViessmannHeatOptionsFlow(OptionsFlow):
    """Handle options flow for ViessmannHeat."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        current_hold = self.config_entry.options.get(
            CONF_HOLD_MINUTES, DEFAULT_HOLD_MINUTES
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL, default=current_interval
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=300)),
                    vol.Required(
                        CONF_HOLD_MINUTES, default=current_hold
                    ): vol.All(vol.Coerce(int), vol.Range(min=0, max=MAX_HOLD_MINUTES)),
                }
            ),
        )
