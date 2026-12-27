"""Shared entity metadata."""
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NexusConfigEntry
from .const import CONF_MACHINE_NAME, DOMAIN
from .coordinator import NexusCoordinator


class NexusEntity(CoordinatorEntity[NexusCoordinator]):
    """Entity belonging to the configured Nexus PC."""

    _attr_has_entity_name = True

    def __init__(self, entry: NexusConfigEntry, key: str) -> None:
        super().__init__(entry.runtime_data)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        data = self.coordinator.data
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data.get(CONF_MACHINE_NAME, "Nexus"),
            manufacturer="Nexus",
            model="Nexus service",
            sw_version=data.version if data else None,
        )
