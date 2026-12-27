"""Nexus RGB integration."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .api import NexusClient
from .const import CONF_DAY_PRESET, CONF_FINGERPRINT, CONF_NIGHT_PRESET, CONF_SOLAR_ENABLED, CONF_TOKEN, DOMAIN
from .coordinator import NexusCoordinator
from .solar import NexusSolarScheduler

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SELECT, Platform.SENSOR]
type NexusConfigEntry = ConfigEntry[NexusCoordinator]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STATIC_URL = f"/{DOMAIN}"
CARD_VERSION = "0.4.0"
CARD_URL = f"{STATIC_URL}/nexus-rgb-card.js?v={CARD_VERSION}"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card once per HA run, even while the Nexus PC is offline."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), False),
    ])
    # The card remains available during config-entry retries/reloads and shows
    # offline state. This static, credential-free asset lives until HA restarts.
    add_extra_js_url(hass, CARD_URL)
    return True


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
