"""Fixtures: a fake ShowPilot (its /api/integration) on localhost."""

from __future__ import annotations

import asyncio
import copy
import json
from unittest.mock import patch

from aiohttp import web
import pytest

KEY = "sph_test-key"


def song(name: str, started: str = "2026-12-01T00:00:00.000Z", **more) -> dict:
    return {"name": name, "title": name, "artist": None, "durationSeconds": 180, "psa": False, "startedAt": started, **more}


def _state() -> dict:
    return {
        "id": "0123456789abcdef",
        "version": "0.33.288-beta.22",
        "showName": "Test Lights",
        "mode": "JUKEBOX",
        "playing": False,
        "nowPlaying": None,
        "upNext": None,
        "viewers": 3,
        "listeners": 1,
        "queueLength": 0,
        "votes": 0,
        "recentRequests": [{"id": 7, "name": "Old", "title": "Old", "at": "2026-12-01T00:00:00.000Z"}],
        "showPlayer": {"connected": True, "version": "0.14.45"},
        "viewerPages": [
            {"id": 1, "name": "Christmas", "active": True},
            {"id": 2, "name": "Cancelled", "active": False},
            {"id": 3, "name": "Cancelled", "active": False},
        ],
    }


class FakeShowPilot:
    """Enough of ShowPilot for the integration."""

    def __init__(self) -> None:
        self.state = _state()
        self.keys = {KEY}
        self.calls = 0
        self.runner: web.AppRunner | None = None
        self.port = 0
        self.stopping = False

    def full(self) -> dict:
        return {"rev": str(hash(json.dumps(self.state, sort_keys=True))), **copy.deepcopy(self.state)}

    def go_live(self, page_id: int) -> None:
        for page in self.state["viewerPages"]:
            page["active"] = page["id"] == page_id

    async def h_state(self, request: web.Request) -> web.Response:
        self.calls += 1
        if request.headers.get("Authorization") not in {f"Bearer {k}" for k in self.keys}:
            return web.json_response({"error": "Unknown key."}, status=401)
        wait = float(request.query.get("wait", 0))
        deadline = asyncio.get_running_loop().time() + wait
        while wait and not self.stopping and request.transport is not None and self.full()["rev"] == request.query.get("rev") and asyncio.get_running_loop().time() < deadline:
            await asyncio.sleep(0.02)
            if request.headers["Authorization"][7:] not in self.keys:
                return web.json_response({"error": "This key was deleted."}, status=401)
        return web.json_response(self.full())

    async def h_page(self, request: web.Request) -> web.Response:
        page_id = (await request.json())["id"]
        if not any(p["id"] == page_id for p in self.state["viewerPages"]):
            return web.json_response({"error": "That viewer page doesn’t exist."}, status=404)
        self.go_live(page_id)
        return web.json_response({"ok": True})

    async def start(self) -> None:
        self.stopping = False
        app = web.Application()
        app.router.add_get("/api/integration/state", self.h_state)
        app.router.add_post("/api/integration/viewer-page", self.h_page)
        self.runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", self.port)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        self.stopping = True
        await asyncio.sleep(0.05)  # older aiohttp leaves waiting calls running
        if self.runner:
            await self.runner.cleanup()
            self.runner = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
def fast():
    with (
        patch("custom_components.showpilot.const.RECONNECT_DELAYS", [0.05]),
        patch("custom_components.showpilot.const.MIN_SECONDS_BETWEEN_CALLS", 0.02),
        patch("custom_components.showpilot.const.SHOW_STOPPED_AFTER", 0.4),
        patch("custom_components.showpilot.const.WAIT_SECONDS", 2),
    ):
        yield


@pytest.fixture
async def showpilot(socket_enabled):
    fake = FakeShowPilot()
    await fake.start()
    yield fake
    await fake.stop()


async def wait_for(predicate, timeout: float = 5) -> None:
    """Let the event loop run until predicate() is true."""
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.02)
