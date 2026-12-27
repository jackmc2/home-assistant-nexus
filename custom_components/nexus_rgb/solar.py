"""Optional Home Assistant sunrise/sunset scheduler for Nexus presets."""
from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_sunrise, async_track_sunset
from homeassistant.helpers.sun import is_up

from .coordinator import NexusCoordinator
from .schedule_policy import SolarSchedulePolicy

_LOGGER = logging.getLogger(__name__)


class NexusSolarScheduler:
    """Apply on sun events and reconnection, never on every polling cycle."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, coordinator: NexusCoordinator, day_id: str, night_id: str) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.policy = SolarSchedulePolicy(day_id, night_id)
        self._subscriptions = []
        self._pending: str | None = None
        self._task: asyncio.Task | None = None
        self._stopped = False

    @callback
    def async_start(self) -> None:
        """Subscribe to native solar events and apply the current phase."""
        try:
            # Validate solar calculations before attaching listeners.
            is_up(self.hass)
            self._subscriptions.append(async_track_sunrise(self.hass, self._sunrise))
            self._subscriptions.append(async_track_sunset(self.hass, self._sunset))
        except ValueError:
            _LOGGER.warning("Cannot calculate sunrise/sunset for this Home Assistant location; solar preset schedule disabled until reload")
            self.async_stop()
            return
        self._subscriptions.append(self.coordinator.async_add_listener(self._on_update))
        self._on_update()

    @callback
    def _sunrise(self) -> None:
        self._queue(daylight=True)

    @callback
    def _sunset(self) -> None:
        self._queue(daylight=False)

    @callback
    def _on_update(self) -> None:
        if self.policy.observe_connection(self.coordinator.last_update_success):
            try:
                self._queue(daylight=is_up(self.hass))
            except ValueError:
                _LOGGER.warning("Cannot determine current solar phase; Nexus preset was not changed")

    @callback
    def _queue(self, *, daylight: bool) -> None:
        if self._stopped or not self.coordinator.last_update_success:
            # A missed event is caught up using the actual solar phase on reconnect.
            return
        self._pending = self.policy.target(daylight=daylight)
        if self._task is None or self._task.done():
            self._task = self.entry.async_create_background_task(
                self.hass, self._apply_pending(), "Nexus RGB solar preset", eager_start=False
            )

    async def _apply_pending(self) -> None:
        """Serialize event actions; a newer event replaces an older pending one."""
        while not self._stopped and self._pending is not None:
            preset_id, self._pending = self._pending, None
            if not self.coordinator.last_update_success:
                continue
            try:
                await self.coordinator.async_select_preset_id(preset_id)
            except HomeAssistantError as exc:
                # Do not silently select a different preset if it has been deleted.
                # The next sun event / reconnection can try again.
                _LOGGER.warning("Scheduled Nexus preset was not applied: %s", exc)

    @callback
    def async_stop(self) -> None:
        self._stopped = True
        self._pending = None
        for unsubscribe in self._subscriptions:
            unsubscribe()
        self._subscriptions.clear()
        if self._task is not None and not self._task.done():
            self._task.cancel()
