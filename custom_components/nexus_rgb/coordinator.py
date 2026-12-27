"""Poll Nexus and verify preset activation."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NexusAuthError, NexusCertificateError, NexusClient, NexusData, NexusError
from .const import SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


class NexusCoordinator(DataUpdateCoordinator[NexusData]):
    """Coordinate one HTTPS connection per Nexus PC."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: NexusClient) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name="Nexus RGB", update_interval=timedelta(seconds=SCAN_INTERVAL))
        self.client = client
        self._activation_lock = asyncio.Lock()

    async def _async_update_data(self) -> NexusData:
        try:
            return await self.client.get_snapshot()
        except (NexusAuthError, NexusCertificateError) as exc:
            raise ConfigEntryAuthFailed(str(exc)) from exc
        except NexusError as exc:
            raise UpdateFailed(str(exc)) from exc

    async def async_select_preset(self, option: str) -> None:
        """Resolve an option label and delegate to the ID-based operation."""
        if not self.last_update_success or self.data is None:
            raise HomeAssistantError("Nexus is unavailable")
        preset = next((p for p in self.data.presets if p.option == option), None)
        if preset is None:
            raise HomeAssistantError("Nexus preset no longer exists")
        await self.async_select_preset_id(preset.id)

    async def async_select_preset_id(self, preset_id: str) -> None:
        """Activate a stable preset ID and confirm it from Nexus."""
        async with self._activation_lock:
            if not self.last_update_success or self.data is None:
                raise HomeAssistantError("Nexus is unavailable")
            if not any(p.id == preset_id for p in self.data.presets):
                raise HomeAssistantError("Nexus preset no longer exists")
            if self.data.active_id == preset_id:
                return
            try:
                await self.client.activate_preset(preset_id)
            except (NexusAuthError, NexusCertificateError) as exc:
                # Refresh to trigger Home Assistant's standard reauthentication flow.
                await self.async_refresh()
                raise HomeAssistantError("Nexus authentication failed; re-pair the integration") from exc
            except NexusError as exc:
                raise HomeAssistantError(str(exc)) from exc
            await self.async_refresh()
            if not self.last_update_success or self.data is None or self.data.active_id != preset_id:
                raise HomeAssistantError("Nexus did not confirm the requested active preset")
