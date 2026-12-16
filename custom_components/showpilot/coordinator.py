"""Live connection to one ShowPilot.

One call is always open: ShowPilot answers it when something changes. Every
answer updates the entities, and what changed is fired on the event bus
(showpilot_event) for the device triggers.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import const
from .api import ShowPilotAuthError, ShowPilotClient, ShowPilotError
from .const import DOMAIN, EVENT

_LOGGER = logging.getLogger(__name__)

type ShowPilotConfigEntry = ConfigEntry[ShowPilotCoordinator]


def page_options(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The viewer pages by the name shown in Home Assistant.

    ShowPilot allows two pages with the same name; a list of options doesn't,
    so the second becomes "Name (2)".
    """
    out: dict[str, dict[str, Any]] = {}
    for page in state["viewerPages"]:
        base = label = str(page.get("name") or f"Page {page['id']}")
        n = 2
        while label in out:
            label = f"{base} ({n})"
            n += 1
        out[label] = page
    return out


def active_page(state: dict[str, Any]) -> str | None:
    """The option that is live now."""
    return next((label for label, page in page_options(state).items() if page.get("active")), None)


class ShowPilotCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Hold ShowPilot's latest status."""

    config_entry: ShowPilotConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ShowPilotConfigEntry, client: ShowPilotClient) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=None)
        self.client = client
        self.uid = entry.unique_id or entry.entry_id
        self._last_request: int = 0
        self._show_on = False
        self._song: tuple[Any, Any] | None = None  # the last song announced
        self._stop_timer: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------ first state
    async def _async_update_data(self) -> dict[str, Any]:
        """Read the status once (setup, or someone asked for a refresh)."""
        try:
            state = await self.client.state()
        except ShowPilotAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except ShowPilotError as err:
            raise UpdateFailed(str(err)) from err
        if self.data is None:
            # What's already going on isn't news.
            self._show_on = bool(state.get("playing"))
            self._song = self._song_key(state)
            self._last_request = self._newest_request(state)
        else:
            self._note_changes(self.data, state)
        return state

    def start(self) -> None:
        """Follow ShowPilot from now on (after the first refresh)."""
        self.config_entry.async_create_background_task(self.hass, self._follow(), f"{DOMAIN} live status")
        self.config_entry.async_on_unload(self._cancel_stop_timer)

    async def _follow(self) -> None:
        loop = self.hass.loop
        failures = 0
        while True:
            started = loop.time()
            try:
                if failures:  # trying again: answer right away
                    state = await self.client.state()
                else:
                    state = await self.client.state(self.data["rev"], const.WAIT_SECONDS)
            except ShowPilotAuthError as err:
                self.async_set_update_error(err)
                self.config_entry.async_start_reauth(self.hass)
                return
            except ShowPilotError as err:
                # One failed call is tried again at once; entities go
                # unavailable only if that fails too.
                if failures:
                    self.async_set_update_error(UpdateFailed(str(err)))
                delays = const.RECONNECT_DELAYS
                await asyncio.sleep(delays[min(failures, len(delays)) - 1] if failures else 0.5)
                failures += 1
                continue
            failures = 0
            if not self.last_update_success:
                # Requests made during the outage aren't news any more.
                self._last_request = self._newest_request(state)
            old = self.data
            if state["rev"] != old["rev"] or not self.last_update_success:
                self.async_set_updated_data(state)
                self._note_changes(old, state)
            await asyncio.sleep(max(0.0, const.MIN_SECONDS_BETWEEN_CALLS - (loop.time() - started)))

    # ------------------------------------------------------------ what changed
    @staticmethod
    def _newest_request(state: dict[str, Any]) -> int:
        return max((r["id"] for r in state.get("recentRequests") or []), default=0)

    @staticmethod
    def _song_key(state: dict[str, Any]) -> tuple[Any, Any] | None:
        song = state.get("nowPlaying")
        return (song.get("name"), song.get("startedAt")) if song else None

    @callback
    def _note_changes(self, old: dict[str, Any], new: dict[str, Any]) -> None:
        was, now = bool((old.get("showPlayer") or {}).get("connected")), bool((new.get("showPlayer") or {}).get("connected"))
        if was != now:
            self._fire(const.PLAYER_CONNECTED if now else const.PLAYER_DISCONNECTED)

        song = new.get("nowPlaying") or {}
        if new.get("playing"):
            self._cancel_stop_timer()
            if not self._show_on:
                self._show_on = True
                self._fire(const.SHOW_STARTED, self._song_data(song))
            if (key := self._song_key(new)) != self._song:
                self._song = key
                self._fire(const.SONG_STARTED, self._song_data(song))
        elif self._show_on and self._stop_timer is None:
            self._stop_timer = async_call_later(self.hass, const.SHOW_STOPPED_AFTER, self._show_stopped)

        for req in new.get("recentRequests") or []:
            if req["id"] > self._last_request:
                self._last_request = req["id"]
                self._fire(const.REQUEST_RECEIVED, {"title": req.get("title"), "sequence": req.get("name")})

        page = active_page(new)
        if page != active_page(old):
            self._fire(const.VIEWER_PAGE_CHANGED, {"viewer_page": page})

    @callback
    def _show_stopped(self, _now: datetime) -> None:
        self._stop_timer = None
        self._show_on = False
        self._fire(const.SHOW_STOPPED)

    @callback
    def _cancel_stop_timer(self) -> None:
        if self._stop_timer is not None:
            self._stop_timer()
            self._stop_timer = None

    @staticmethod
    def _song_data(song: dict[str, Any]) -> dict[str, Any]:
        return {"title": song.get("title"), "artist": song.get("artist"), "sequence": song.get("name"), "psa": bool(song.get("psa"))}

    @callback
    def _fire(self, event: str, data: dict[str, Any] | None = None) -> None:
        device = dr.async_get(self.hass).async_get_device(identifiers={(DOMAIN, self.uid)})
        self.hass.bus.async_fire(EVENT, {"device_id": device.id if device else None, "type": event, **(data or {})})

    # ------------------------------------------------------------ device
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.uid)},
            name="ShowPilot",
            manufacturer="ShowPilot",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"{self.client.url}/admin/",
            sw_version=str((self.data or {}).get("version") or "") or None,
        )
