"""The integration against a fake ShowPilot."""

from __future__ import annotations

import asyncio

import pytest

from homeassistant import config_entries
from homeassistant.components.device_automation import DeviceAutomationType
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events, async_get_device_automations

from custom_components.showpilot.api import normalize_url
from custom_components.showpilot.const import DOMAIN, EVENT, EVENT_TYPES
from custom_components.showpilot.diagnostics import async_get_config_entry_diagnostics

from .conftest import KEY, FakeShowPilot, song, wait_for


async def add(hass, showpilot: FakeShowPilot) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=showpilot.state["id"], title="Test Lights", data={CONF_URL: showpilot.url, CONF_API_KEY: KEY}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def types(events) -> list[str]:
    return [e.data["type"] for e in events]


def test_addresses():
    assert normalize_url(" 192.0.2.10:3100 ") == "http://192.0.2.10:3100"
    assert normalize_url("http://host:3100/admin/#x") == "http://host:3100"
    assert normalize_url("https://lights.example.com/") == "https://lights.example.com"
    for bad in ("", "ftp://host", "http://", "http://host:notaport"):
        with pytest.raises(ValueError):
            normalize_url(bad)


async def test_setup_flow(hass, showpilot):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM

    async def submit(url, key):
        return await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_URL: url, CONF_API_KEY: key})

    assert (await submit("ftp://x", KEY))["errors"] == {CONF_URL: "invalid_url"}
    assert (await submit(showpilot.url, "sph_wrong"))["errors"] == {CONF_API_KEY: "invalid_auth"}
    assert (await submit("127.0.0.1:1", KEY))["errors"] == {"base": "cannot_connect"}
    done = await submit(showpilot.url + "/admin/", f" {KEY} ")
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert done["title"] == "Test Lights"
    assert done["data"] == {CONF_URL: showpilot.url, CONF_API_KEY: KEY}
    await hass.async_block_till_done()

    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    again = await hass.config_entries.flow.async_configure(again["flow_id"], {CONF_URL: showpilot.url, CONF_API_KEY: KEY})
    assert again["reason"] == "already_configured"


async def test_not_a_showpilot_with_home_assistant(hass, showpilot):
    """Something answers, but without ShowPilot's status."""
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    del showpilot.state["viewerPages"]
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_URL: showpilot.url, CONF_API_KEY: KEY})
    assert result["errors"] == {"base": "unsupported"}


async def test_entities_follow_the_show(hass, showpilot):
    await add(hass, showpilot)
    assert hass.states.get("binary_sensor.showpilot_playing").state == "off"
    assert hass.states.get("binary_sensor.showpilot_show_player").state == "on"
    assert hass.states.get("sensor.showpilot_now_playing").state == "unknown"
    assert hass.states.get("sensor.showpilot_viewer_mode").state == "jukebox"
    assert hass.states.get("sensor.showpilot_viewers").state == "3"

    showpilot.state.update(playing=True, nowPlaying=song("alpha", title="Alpha", artist="Band"), upNext={**song("Bravo"), "source": "schedule"}, queueLength=2)
    await wait_for(lambda: hass.states.get("sensor.showpilot_now_playing").state == "Alpha")
    now = hass.states.get("sensor.showpilot_now_playing")
    assert now.attributes["artist"] == "Band" and now.attributes["sequence"] == "alpha"
    assert hass.states.get("sensor.showpilot_up_next").state == "Bravo"
    assert hass.states.get("sensor.showpilot_requests_waiting").state == "2"
    assert hass.states.get("binary_sensor.showpilot_playing").state == "on"


async def test_quiet_show_is_not_polled_hard(hass, showpilot):
    await add(hass, showpilot)
    await asyncio.sleep(1)
    assert showpilot.calls <= 3


async def test_viewer_page(hass, showpilot):
    await add(hass, showpilot)
    page = hass.states.get("select.showpilot_viewer_page")
    assert page.state == "Christmas"
    assert page.attributes["options"] == ["Christmas", "Cancelled", "Cancelled (2)"]

    async def pick(option):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.showpilot_viewer_page", "option": option}, blocking=True
        )

    await pick("Cancelled (2)")
    assert [p["id"] for p in showpilot.state["viewerPages"] if p["active"]] == [3]
    await wait_for(lambda: hass.states.get("select.showpilot_viewer_page").state == "Cancelled (2)")

    # Changed in ShowPilot: the list follows. A template added there shows up.
    showpilot.go_live(1)
    showpilot.state["viewerPages"].append({"id": 4, "name": "Easter", "active": False})
    await wait_for(lambda: hass.states.get("select.showpilot_viewer_page").state == "Christmas")
    assert "Easter" in hass.states.get("select.showpilot_viewer_page").attributes["options"]

    # Deleted in ShowPilot a moment before it's picked.
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data
    coordinator.data["viewerPages"].append({"id": 99, "name": "Gone", "active": False})
    with pytest.raises(HomeAssistantError, match="exist"):
        await pick("Gone")


async def test_events(hass, showpilot):
    entry = await add(hass, showpilot)
    events = async_capture_events(hass, EVENT)
    showpilot.state.update(playing=True, nowPlaying=song("Alpha"))
    await wait_for(lambda: len(events) >= 2)
    assert types(events) == ["show_started", "song_started"]
    assert events[1].data["title"] == "Alpha"
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.unique_id)})
    assert events[0].data["device_id"] == device.id

    # A short silence between two songs isn't the end of the show.
    events.clear()
    showpilot.state.update(playing=False, nowPlaying=None)
    await asyncio.sleep(0.2)
    showpilot.state.update(playing=True, nowPlaying=song("Bravo", "2026-12-01T00:03:00.000Z"))
    await wait_for(lambda: events)
    await asyncio.sleep(0.5)
    assert types(events) == ["song_started"]

    # The same song coming back after a gap in the reports isn't a new song.
    events.clear()
    showpilot.state.update(playing=False, nowPlaying=None)
    await asyncio.sleep(0.15)
    showpilot.state.update(playing=True, nowPlaying=song("Bravo", "2026-12-01T00:03:00.000Z"))
    await asyncio.sleep(0.6)
    assert types(events) == []

    showpilot.state["recentRequests"] += [{"id": 8, "name": "c", "title": "Charlie"}, {"id": 9, "name": "d", "title": "Delta"}]
    await wait_for(lambda: len(events) == 2)
    assert [e.data["title"] for e in events] == ["Charlie", "Delta"]

    events.clear()
    showpilot.go_live(2)
    await wait_for(lambda: events)
    assert events[0].data["viewer_page"] == "Cancelled"

    events.clear()
    showpilot.state.update(playing=False, nowPlaying=None, showPlayer={"connected": False, "version": None})
    await wait_for(lambda: len(events) == 2)
    assert types(events) == ["player_disconnected", "show_stopped"]


async def test_device_triggers(hass, showpilot):
    entry = await add(hass, showpilot)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.unique_id)})
    triggers = await async_get_device_automations(hass, DeviceAutomationType.TRIGGER, device.id)
    assert {t["type"] for t in triggers if t["domain"] == DOMAIN} == set(EVENT_TYPES)

    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "trigger": {"platform": "device", "domain": DOMAIN, "device_id": device.id, "type": "show_started"},
                "action": {
                    "service": "select.select_option",
                    "target": {"entity_id": "select.showpilot_viewer_page"},
                    "data": {"option": "Cancelled"},
                },
            }
        },
    )
    showpilot.state.update(playing=True, nowPlaying=song("Alpha"))
    await wait_for(lambda: hass.states.get("select.showpilot_viewer_page").state == "Cancelled")


async def test_outage(hass, showpilot):
    await add(hass, showpilot)
    events = async_capture_events(hass, EVENT)
    await showpilot.stop()
    await wait_for(lambda: hass.states.get("sensor.showpilot_viewers").state == "unavailable")
    showpilot.state["viewers"] = 9
    showpilot.state["recentRequests"].append({"id": 8, "name": "c", "title": "Charlie"})
    await showpilot.start()
    await wait_for(lambda: hass.states.get("sensor.showpilot_viewers").state == "9")
    assert types(events) == []  # a request from during the outage isn't announced late


async def test_not_running_at_start(hass, showpilot):
    await showpilot.stop()
    entry = MockConfigEntry(domain=DOMAIN, unique_id="x", data={CONF_URL: showpilot.url, CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.SETUP_RETRY


async def test_deleted_key_asks_for_a_new_one(hass, showpilot):
    entry = await add(hass, showpilot)
    showpilot.keys = {"sph_new"}
    await wait_for(lambda: hass.config_entries.flow.async_progress())
    await hass.async_block_till_done()
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["source"] == "reauth"
    assert (await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_API_KEY: KEY}))["errors"]
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_API_KEY: "sph_new"})
    assert done["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_API_KEY] == "sph_new"
    assert hass.states.get("sensor.showpilot_viewers").state == "3"


async def test_reconfigure(hass, showpilot):
    entry = await add(hass, showpilot)
    flow = await entry.start_reconfigure_flow(hass)
    showpilot.state["id"] = "someone-else"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_URL: showpilot.url, CONF_API_KEY: KEY})
    assert result["reason"] == "wrong_showpilot"
    showpilot.state["id"] = entry.unique_id
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_URL: showpilot.url, CONF_API_KEY: KEY})
    assert result["reason"] == "reconfigure_successful"


async def test_unload_and_diagnostics(hass, showpilot):
    entry = await add(hass, showpilot)
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    assert KEY not in text and "127.0.0.1" not in text and "Test Lights" not in text and "Christmas" in text
    assert await hass.config_entries.async_unload(entry.entry_id)
    await asyncio.sleep(0.1)
    before = showpilot.calls
    await asyncio.sleep(0.5)
    assert showpilot.calls == before
