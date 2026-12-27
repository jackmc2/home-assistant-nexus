"""Nexus RGB integration."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import NexusClient
from .const import CONF_DAY_PRESET, CONF_FINGERPRINT, CONF_NIGHT_PRESET, CONF_SOLAR_ENABLED, CONF_TOKEN
from .coordinator import NexusCoordinator
from .solar import NexusSolarScheduler

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SELECT, Platform.SENSOR]
type NexusConfigEntry = ConfigEntry[NexusCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry) -> bool:
    """Set up one paired Nexus service."""
    client = NexusClient(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_FINGERPRINT], entry.data[CONF_TOKEN])
    coordinator = NexusCoordinator(hass, entry, client)
    # Standard setup retry when the PC is stopped or Nexus is still starting.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    day_id = entry.options.get(CONF_DAY_PRESET)
    night_id = entry.options.get(CONF_NIGHT_PRESET)
    if entry.options.get(CONF_SOLAR_ENABLED, False) and day_id and night_id:
        scheduler = NexusSolarScheduler(hass, entry, coordinator, day_id, night_id)
        entry.async_on_unload(scheduler.async_stop)
        scheduler.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NexusConfigEntry) -> bool:
    """Unload platforms. The HA-managed HTTP session remains shared."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
