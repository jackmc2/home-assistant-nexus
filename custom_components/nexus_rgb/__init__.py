"""Nexus RGB integration."""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_registry import async_get as async_get_entity_registry
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .api import NexusClient
from .const import (
    CONF_DAY_PRESET, CONF_DAY_TIME, CONF_FINGERPRINT, CONF_NIGHT_PRESET,
    CONF_NIGHT_TIME, CONF_SCHEDULE_MODE, CONF_SOLAR_ENABLED, CONF_TOKEN,
    DOMAIN, SERVICE_SET_SCHEDULE, SCHEDULE_DISABLED, SCHEDULE_FIXED,
    SCHEDULE_SOLAR,
)
from .coordinator import NexusCoordinator
from .fixed import NexusFixedScheduler, parse_time
from .solar import NexusSolarScheduler

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SELECT, Platform.SENSOR]
type NexusConfigEntry = ConfigEntry[NexusCoordinator]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STATIC_URL = f"/{DOMAIN}"
CARD_VERSION = "0.6.6"
CARD_URL = f"{STATIC_URL}/nexus-rgb-card.js?v={CARD_VERSION}"
STORAGE_VERSION = 1
_SCHEDULE_KEYS = (
    CONF_SCHEDULE_MODE,
    CONF_SOLAR_ENABLED,
    CONF_DAY_PRESET,
    CONF_NIGHT_PRESET,
    CONF_DAY_TIME,
    CONF_NIGHT_TIME,
)

_SCHEDULE_SCHEMA = vol.Schema({
    vol.Required("entity_id"): cv.entity_id,
    vol.Required(CONF_SCHEDULE_MODE): vol.In([SCHEDULE_DISABLED, SCHEDULE_SOLAR, SCHEDULE_FIXED]),
    vol.Optional(CONF_DAY_PRESET): cv.string,
    vol.Optional(CONF_NIGHT_PRESET): cv.string,
    vol.Optional(CONF_DAY_TIME): cv.string,
    vol.Optional(CONF_NIGHT_TIME): cv.string,
})


def _schedule_store(hass: HomeAssistant, entry: NexusConfigEntry) -> Store:
    """Return the durable per-PC schedule store."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.schedule")


def _schedule_values(options: dict[str, object]) -> dict[str, object]:
    """Keep only schedule data in the independent persistent store."""
    return {key: options[key] for key in _SCHEDULE_KEYS if key in options}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the card once per HA run, even while the Nexus PC is offline."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), False),
    ])
    # The card remains available during config-entry retries/reloads and shows
    # offline state. This static, credential-free asset lives until HA restarts.
    add_extra_js_url(hass, CARD_URL)
    hass.services.async_register(DOMAIN, SERVICE_SET_SCHEDULE, _async_set_schedule, schema=_SCHEDULE_SCHEMA)
    return True


async def _async_set_schedule(call: ServiceCall) -> None:
    """Update a paired PC's schedule from a dashboard card or service call."""
    entity_id = call.data["entity_id"]
    registry = async_get_entity_registry(call.hass)
    entity = registry.async_get(entity_id)
    if entity is None or entity.platform != DOMAIN or not entity.config_entry_id:
        raise HomeAssistantError("The entity is not a Nexus RGB entity")
    entry = call.hass.config_entries.async_get_entry(entity.config_entry_id)
    if entry is None or entry.runtime_data is None:
        raise HomeAssistantError("The Nexus RGB entry is not loaded")

    mode = call.data[CONF_SCHEDULE_MODE]
    options = dict(entry.options)
    day_id = call.data.get(CONF_DAY_PRESET, options.get(CONF_DAY_PRESET))
    night_id = call.data.get(CONF_NIGHT_PRESET, options.get(CONF_NIGHT_PRESET))
    if mode in (SCHEDULE_SOLAR, SCHEDULE_FIXED):
        if not day_id or not night_id:
            raise HomeAssistantError("Both day and night presets are required")
        data = entry.runtime_data.data
        if data is None:
            raise HomeAssistantError("One of the selected Nexus presets no longer exists")
        by_id = {preset.id: preset.id for preset in data.presets}
        by_label = {preset.option: preset.id for preset in data.presets}
        day_id = by_id.get(day_id, by_label.get(day_id))
        night_id = by_id.get(night_id, by_label.get(night_id))
        if not day_id or not night_id:
            raise HomeAssistantError("One of the selected Nexus presets no longer exists")
        options[CONF_DAY_PRESET] = day_id
        options[CONF_NIGHT_PRESET] = night_id
    if mode == SCHEDULE_FIXED:
        day_time = call.data.get(CONF_DAY_TIME, options.get(CONF_DAY_TIME))
        night_time = call.data.get(CONF_NIGHT_TIME, options.get(CONF_NIGHT_TIME))
        if not day_time or not night_time:
            raise HomeAssistantError("Both schedule times are required")
        try:
            options[CONF_DAY_TIME] = parse_time(day_time).isoformat(timespec="minutes")
            options[CONF_NIGHT_TIME] = parse_time(night_time).isoformat(timespec="minutes")
        except (TypeError, ValueError) as exc:
            raise HomeAssistantError("Schedule times must use HH:MM format") from exc

    options[CONF_SCHEDULE_MODE] = mode
    options[CONF_SOLAR_ENABLED] = mode == SCHEDULE_SOLAR
    # ConfigEntry options are the persistent source of truth.  The update
    # listener registered in async_setup_entry reloads the entry after HA has
    # saved these options; this also handles changes made from the native
    # options flow and prevents the card from showing a transient-only state.
    # Store this independently from ConfigEntry options as a recovery/source
    # of truth. It survives HA restarts and protects the card configuration
    # from an integration reload or a stale ConfigEntry write.
    await _schedule_store(call.hass, entry).async_save(_schedule_values(options))
    changed = call.hass.config_entries.async_update_entry(entry, options=options)
    if changed:
        # The frontend service call must not complete before the update
        # listener has rebuilt the schedule sensor.  Otherwise an immediate
        # F5 can still fetch the old state even though the options are saved.
        await call.hass.async_block_till_done()


async def _async_reload_entry(hass: HomeAssistant, entry: NexusConfigEntry) -> None:
    """Reload after an options update from the card or native options flow."""
    # Native options-flow changes must use the same durable store as the card.
    await _schedule_store(hass, entry).async_save(_schedule_values(dict(entry.options)))
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry) -> bool:
    """Set up one paired Nexus service."""
    store = _schedule_store(hass, entry)
    stored = await store.async_load()
    current = dict(entry.options)
    if isinstance(stored, dict) and stored:
        # The dedicated store wins over stale options left by a previous
        # reload. Update the in-memory ConfigEntry before entities are made.
        current.update({key: value for key, value in stored.items() if key in _SCHEDULE_KEYS})
    elif _schedule_values(current):
        # Seed the durable store for installations upgraded from pre-0.6.6.
        await store.async_save(_schedule_values(current))
    if current != dict(entry.options):
        hass.config_entries.async_update_entry(entry, options=current)
    client = NexusClient(async_get_clientsession(hass), entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_FINGERPRINT], entry.data[CONF_TOKEN])
    coordinator = NexusCoordinator(hass, entry, client)
    # Standard setup retry when the PC is stopped or Nexus is still starting.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    # Use one update path for both the card service and the native options
    # flow.  OptionsFlowWithReload plus a service-triggered reload can race
    # the ConfigEntry storage write, which made a schedule disappear on F5.
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    day_id = entry.options.get(CONF_DAY_PRESET)
    night_id = entry.options.get(CONF_NIGHT_PRESET)
    schedule_mode = entry.options.get(CONF_SCHEDULE_MODE)
    if schedule_mode is None:
        # Migrate the original v0.2/v0.3 boolean option in memory.
        schedule_mode = SCHEDULE_SOLAR if entry.options.get(CONF_SOLAR_ENABLED, False) else None
    if schedule_mode == SCHEDULE_SOLAR and day_id and night_id:
        scheduler = NexusSolarScheduler(hass, entry, coordinator, day_id, night_id)
        entry.async_on_unload(scheduler.async_stop)
        scheduler.async_start()
    elif schedule_mode == SCHEDULE_FIXED and day_id and night_id and entry.options.get(CONF_DAY_TIME) and entry.options.get(CONF_NIGHT_TIME):
        scheduler = NexusFixedScheduler(
            hass, entry, coordinator, day_id, night_id,
            entry.options[CONF_DAY_TIME], entry.options[CONF_NIGHT_TIME],
        )
        entry.async_on_unload(scheduler.async_stop)
        scheduler.async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NexusConfigEntry) -> bool:
    """Unload platforms. The HA-managed HTTP session remains shared."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

