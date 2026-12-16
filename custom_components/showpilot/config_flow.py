"""Config flow: ShowPilot's address and a key made in its settings."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ShowPilotAuthError, ShowPilotClient, ShowPilotConnectionError, ShowPilotUnsupported
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema({vol.Required(CONF_URL): str, vol.Required(CONF_API_KEY): str})
KEY_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): str})


class ShowPilotConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a ShowPilot, or fix its address or key."""

    VERSION = 1

    async def _check(self, url: str, key: str) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
        """Try the address and key: (status, data to save, errors)."""
        try:
            client = ShowPilotClient(url, key, async_get_clientsession(self.hass))
        except ValueError:
            return {}, {}, {CONF_URL: "invalid_url"}
        try:
            state = await client.state()
        except ShowPilotAuthError:
            return {}, {}, {CONF_API_KEY: "invalid_auth"}
        except ShowPilotConnectionError:
            return {}, {}, {"base": "cannot_connect"}
        except ShowPilotUnsupported:
            return {}, {}, {"base": "unsupported"}
        except Exception:
            _LOGGER.exception("Unexpected error talking to ShowPilot")
            return {}, {}, {"base": "unknown"}
        return state, {CONF_URL: client.url, CONF_API_KEY: key.strip()}, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            state, data, errors = await self._check(user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(str(state["id"]))
                self._abort_if_unique_id_configured(updates=data)
                return self.async_create_entry(title=str(state.get("showName") or "ShowPilot"), data=data)
        return self.async_show_form(
            step_id="user", data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input), errors=errors
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address or key; entities and automations stay."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            state, data, errors = await self._check(user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                if str(state["id"]) != entry.unique_id:
                    return self.async_abort(reason="wrong_showpilot")
                return self.async_update_reload_and_abort(entry, data_updates=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input or entry.data),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The key was deleted in ShowPilot."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            state, data, errors = await self._check(entry.data[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                if str(state["id"]) != entry.unique_id:
                    return self.async_abort(reason="wrong_showpilot")
                return self.async_update_reload_and_abort(entry, data_updates=data)
        return self.async_show_form(step_id="reauth_confirm", data_schema=KEY_SCHEMA, errors=errors)
