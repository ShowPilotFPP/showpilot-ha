"""The integration against a real ShowPilot (not run in CI).

Start a throwaway ShowPilot and set SHOWPILOT_URL, SHOWPILOT_KEY (Settings →
Home Assistant) and SHOWPILOT_TOKEN (the show token, to play the show player).
It changes the live viewer page and puts it back.
"""

from __future__ import annotations

import os
import time

import aiohttp
import pytest

from homeassistant.const import CONF_API_KEY, CONF_URL
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.showpilot.const import DOMAIN, EVENT

from .conftest import wait_for

URL, KEY, TOKEN = (os.environ.get(f"SHOWPILOT_{n}", "") for n in ("URL", "KEY", "TOKEN"))
pytestmark = pytest.mark.skipif(not (URL and KEY and TOKEN), reason="no ShowPilot to test against")


async def test_real(hass, socket_enabled):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="real", data={CONF_URL: URL, CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = async_capture_events(hass, EVENT)

    async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {TOKEN}"}) as player:

        async def report(path, **body):
            async with player.post(f"{URL}/api/plugin/{path}", json=body) as r:
                assert r.status == 200, await r.text()

        await report("heartbeat", pluginVersion="0.14.45")
        await report(
            "sync-sequences",
            playlistName="Show",
            sequences=[{"name": n, "playlistIndex": i + 1} for i, n in enumerate(("Alpha", "Bravo"))],
        )
        await report("playing", sequence="Alpha", seconds_played=0)
        await report("next", sequence="Bravo")
        await wait_for(lambda: hass.states.get("sensor.showpilot_up_next").state == "Bravo")
        assert hass.states.get("sensor.showpilot_now_playing").state == "Alpha"
        assert hass.states.get("binary_sensor.showpilot_show_player").state == "on"

        # The reports a show player sends every second don't count as changes.
        data = entry.runtime_data.data
        for second in range(1, 5):
            await report("playing", sequence="Alpha", seconds_played=second)
            await report("position", sequence="Alpha", position=second)
            await report("heartbeat", pluginVersion="0.14.45")
        assert entry.runtime_data.data["rev"] == data["rev"]

        t0 = time.monotonic()
        await report("playing", sequence="Bravo", seconds_played=0)
        await wait_for(lambda: hass.states.get("sensor.showpilot_now_playing").state == "Bravo")
        print(f"a new song reached Home Assistant after {time.monotonic() - t0:.2f} s")
        assert time.monotonic() - t0 < 2.5

    page = hass.states.get("select.showpilot_viewer_page")
    other = next(o for o in page.attributes["options"] if o != page.state)
    for option in (other, page.state):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.showpilot_viewer_page", "option": option}, blocking=True
        )
        await wait_for(lambda o=option: hass.states.get("select.showpilot_viewer_page").state == o)
    kinds = [e.data["type"] for e in events]
    assert kinds[0] == "player_connected"
    assert kinds.count("show_started") == 1 and kinds.count("song_started") == 2 and kinds.count("viewer_page_changed") == 2
