"""The live viewer page."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import ShowPilotError
from .coordinator import ShowPilotConfigEntry, ShowPilotCoordinator, active_page, page_options
from .entity import ShowPilotEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: ShowPilotConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ViewerPage(entry.runtime_data)])


class ViewerPage(ShowPilotEntity, SelectEntity):
    """Every template in ShowPilot; picking one makes it live."""

    def __init__(self, coordinator: ShowPilotCoordinator) -> None:
        super().__init__(coordinator, "viewer_page")

    @property
    def options(self) -> list[str]:
        return list(page_options(self.coordinator.data))

    @property
    def current_option(self) -> str | None:
        return active_page(self.coordinator.data)

    async def async_select_option(self, option: str) -> None:
        page = page_options(self.coordinator.data)[option]
        try:
            await self.coordinator.client.set_viewer_page(page["id"])
        except ShowPilotError as err:
            raise HomeAssistantError(f"ShowPilot: {err}") from err
        # ShowPilot reports the change itself within a second.
