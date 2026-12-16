"""Download diagnostics: the last status, without the key, address or show name."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant

from .coordinator import ShowPilotConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ShowPilotConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_API_KEY, CONF_URL}),
        "connected": coordinator.last_update_success,
        "status": async_redact_data(coordinator.data or {}, {"id", "showName"}),
    }
