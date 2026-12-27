"""Nexus version and current lighting effect."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NexusConfigEntry
from .entity import NexusEntity


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([NexusEffect(entry, "effect"), NexusVersion(entry, "version")])


class NexusEffect(NexusEntity, SensorEntity):
    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        return data.effect if data else None

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None


class NexusVersion(NexusEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        return data.version if data else None
