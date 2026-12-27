"""Nexus availability and lighting engine state."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NexusConfigEntry
from .entity import NexusEntity


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([NexusConnection(entry, "connection"), NexusLightingRunning(entry, "lighting_running")])


class NexusConnection(NexusEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success


class NexusLightingRunning(NexusEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return data.lighting_running if data else None

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None
