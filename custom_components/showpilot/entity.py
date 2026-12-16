"""Base entity for the ShowPilot integration."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import ShowPilotCoordinator


class ShowPilotEntity(CoordinatorEntity[ShowPilotCoordinator]):
    """An entity on the ShowPilot device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ShowPilotCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = coordinator.device_info()
