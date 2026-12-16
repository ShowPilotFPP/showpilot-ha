"""Client for ShowPilot's Home Assistant API (/api/integration).

One call at a time: GET /state?rev=<last seen>&wait=25 is answered as soon as
something changes, or after 25 seconds with the same state. Signing in is a
key made in ShowPilot under Settings → Home Assistant, sent as a Bearer header.
"""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
from yarl import URL


class ShowPilotError(Exception):
    """ShowPilot refused a request or answered something unexpected."""


class ShowPilotConnectionError(ShowPilotError):
    """ShowPilot could not be reached."""


class ShowPilotAuthError(ShowPilotError):
    """ShowPilot doesn't know this key."""


class ShowPilotUnsupported(ShowPilotError):
    """Something answered, but not a ShowPilot that supports Home Assistant."""


def normalize_url(text: str) -> str:
    """'192.0.2.10:3100' or 'http://host/admin/' -> 'http://192.0.2.10:3100'.

    Raises ValueError when it isn't a usable address.
    """
    text = text.strip()
    if "://" not in text:
        text = f"http://{text}"
    url = URL(text)
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("not a web address")
    return str(url.origin()).rstrip("/")


class ShowPilotClient:
    """Talk to one ShowPilot."""

    def __init__(self, url: str, key: str, session: aiohttp.ClientSession) -> None:
        self.url = normalize_url(url)
        self._key = key.strip()
        self._session = session

    async def _request(
        self, method: str, path: str, *, params: dict[str, str] | None = None, json: Any = None, timeout: float = 15
    ) -> Any:
        try:
            async with self._session.request(
                method,
                f"{self.url}/api/integration{path}",
                params=params,
                json=json,
                headers={"Authorization": f"Bearer {self._key}"},
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp:
                try:
                    data = await resp.json(content_type=None)
                except ValueError:
                    data = None
                status = resp.status
                final = resp.url
        except (aiohttp.ClientError, TimeoutError, asyncio.TimeoutError) as err:
            raise ShowPilotConnectionError(f"can't reach ShowPilot at {self.url}: {err or type(err).__name__}") from err
        if status >= 500:
            # A tunnel or proxy in front of a ShowPilot that's down answers 502/530.
            raise ShowPilotConnectionError(f"ShowPilot at {self.url} answered HTTP {status}")
        message = data.get("error") if isinstance(data, dict) else None
        if status == 401:
            raise ShowPilotAuthError(message or "ShowPilot doesn't know this key")
        if status >= 400 and message and method != "GET":
            raise ShowPilotError(message)
        if status >= 400 or not isinstance(data, dict):
            raise ShowPilotUnsupported(f"{self.url} answered HTTP {status} without ShowPilot's status")
        # Sent on to another address (http to https, say): use that from now on.
        if method == "GET" and final.origin() != URL(self.url).origin():
            self.url = str(final.origin()).rstrip("/")
        return data

    async def state(self, rev: str | None = None, wait: int = 0) -> dict[str, Any]:
        """The show's status; with rev and wait, held until something changes."""
        params = {"rev": rev, "wait": str(wait)} if rev and wait else None
        data = await self._request("GET", "/state", params=params, timeout=15 + wait)
        if "rev" not in data or "id" not in data or not isinstance(data.get("viewerPages"), list):
            raise ShowPilotUnsupported(f"{self.url} didn't answer with ShowPilot's status")
        return data

    async def set_viewer_page(self, page_id: int) -> None:
        """Make a viewer page live."""
        await self._request("POST", "/viewer-page", json={"id": page_id})
