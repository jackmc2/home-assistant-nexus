"""Nexus RGB layout preset selector."""
from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NexusConfigEntry
from .entity import NexusEntity


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([NexusPresetSelect(entry, "preset")])


class NexusPresetSelect(NexusEntity, SelectEntity):
    """Expose the actual list of presets, not hardcoded names."""

    @property
    def options(self) -> list[str]:
        data = self.coordinator.data
        return [preset.option for preset in data.presets] if data else []

    @property
    def current_option(self) -> str | None:
        data = self.coordinator.data
        return data.active_option if data else None

    @property
    def available(self) -> bool:
        return super().available and bool(self.options)

    @property
    def extra_state_attributes(self) -> dict[str, dict[str, str]]:
        """Expose the stable IDs behind the human-readable select options."""
        data = self.coordinator.data
        return {"preset_ids": {preset.option: preset.id for preset in data.presets}} if data else {"preset_ids": {}}

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_select_preset(option)
