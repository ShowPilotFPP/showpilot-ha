"""Whether a song is playing, and whether the show player is connected."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import ShowPilotConfigEntry, ShowPilotCoordinator
from .entity import ShowPilotEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: ShowPilotConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([Playing(entry.runtime_data), ShowPlayer(entry.runtime_data)])


class Playing(ShowPilotEntity, BinarySensorEntity):
    """On while a song plays."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: ShowPilotCoordinator) -> None:
        super().__init__(coordinator, "playing")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get("playing"))


class ShowPlayer(ShowPilotEntity, BinarySensorEntity):
    """On while FPP (or another show player) is talking to ShowPilot."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ShowPilotCoordinator) -> None:
        super().__init__(coordinator, "show_player")

    @property
    def is_on(self) -> bool:
        return bool((self.coordinator.data.get("showPlayer") or {}).get("connected"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"version": (self.coordinator.data.get("showPlayer") or {}).get("version")}
