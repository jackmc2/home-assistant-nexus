"""Diagnostics: do not include token, fingerprint, IP or pairing data."""
from homeassistant.core import HomeAssistant

from . import NexusConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: NexusConfigEntry) -> dict:
    data = entry.runtime_data.data
    return {
        "connected": entry.runtime_data.last_update_success,
        "version": data.version if data else None,
        "preset_count": len(data.presets) if data else 0,
        "status_supported": data is not None and data.lighting_running is not None,
    }
