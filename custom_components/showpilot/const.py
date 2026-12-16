"""Constants for the ShowPilot integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "showpilot"

# Fired on the event bus for every change below; the device triggers listen to it.
EVENT: Final = "showpilot_event"

SHOW_STARTED: Final = "show_started"
SHOW_STOPPED: Final = "show_stopped"
SONG_STARTED: Final = "song_started"
REQUEST_RECEIVED: Final = "request_received"
VIEWER_PAGE_CHANGED: Final = "viewer_page_changed"
PLAYER_CONNECTED: Final = "player_connected"
PLAYER_DISCONNECTED: Final = "player_disconnected"
EVENT_TYPES: Final = (
    SHOW_STARTED,
    SHOW_STOPPED,
    SONG_STARTED,
    REQUEST_RECEIVED,
    VIEWER_PAGE_CHANGED,
    PLAYER_CONNECTED,
    PLAYER_DISCONNECTED,
)

# How long nothing must play before "show stopped", so the short silence
# between two songs doesn't stop and start the show.
SHOW_STOPPED_AFTER = 15.0

# One call to ShowPilot waits this long for a change (ShowPilot allows 25 s).
WAIT_SECONDS = 25
# Never ask more often than this, whatever ShowPilot answers.
MIN_SECONDS_BETWEEN_CALLS = 0.5
RECONNECT_DELAYS = [2, 5, 10, 30]
