"""Songs, viewer mode and counts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import ShowPilotConfigEntry, ShowPilotCoordinator
from .entity import ShowPilotEntity

PARALLEL_UPDATES = 0

MODES = ["voting", "jukebox", "race", "listen", "off"]


def _title(song: dict[str, Any] | None) -> str | None:
    return str(song["title"])[:255] if song and song.get("title") else None


def _song_attributes(song: dict[str, Any] | None) -> dict[str, Any]:
    song = song or {}
    return {"artist": song.get("artist"), "sequence": song.get("name"), "duration": song.get("durationSeconds"), "psa": bool(song.get("psa"))}


def _mode(state: dict[str, Any]) -> str | None:
    mode = str(state.get("mode") or "").lower()
    return mode if mode in MODES else None


@dataclass(frozen=True, kw_only=True)
class ShowPilotSensorDescription(SensorEntityDescription):
    """A sensor and where its value is in ShowPilot's status."""

    value: Callable[[dict[str, Any]], StateType]
    attributes: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSORS = (
    ShowPilotSensorDescription(
        key="now_playing",
        value=lambda s: _title(s.get("nowPlaying")),
        attributes=lambda s: {**_song_attributes(s.get("nowPlaying")), "started_at": (s.get("nowPlaying") or {}).get("startedAt")},
    ),
    ShowPilotSensorDescription(
        key="up_next",
        value=lambda s: _title(s.get("upNext")),
        attributes=lambda s: {**_song_attributes(s.get("upNext")), "chosen_by": (s.get("upNext") or {}).get("source")},
    ),
    ShowPilotSensorDescription(key="viewer_mode", device_class=SensorDeviceClass.ENUM, options=MODES, value=_mode),
    ShowPilotSensorDescription(key="viewers", state_class=SensorStateClass.MEASUREMENT, value=lambda s: s.get("viewers")),
    ShowPilotSensorDescription(key="listeners", state_class=SensorStateClass.MEASUREMENT, value=lambda s: s.get("listeners")),
    ShowPilotSensorDescription(key="requests_waiting", state_class=SensorStateClass.MEASUREMENT, value=lambda s: s.get("queueLength")),
    ShowPilotSensorDescription(key="votes", state_class=SensorStateClass.MEASUREMENT, value=lambda s: s.get("votes")),
)


async def async_setup_entry(hass: HomeAssistant, entry: ShowPilotConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(ShowPilotSensor(entry.runtime_data, d) for d in SENSORS)


class ShowPilotSensor(ShowPilotEntity, SensorEntity):
    """One value from ShowPilot's status."""

    entity_description: ShowPilotSensorDescription

    def __init__(self, coordinator: ShowPilotCoordinator, description: ShowPilotSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attributes
        return fn(self.coordinator.data) if fn else None
