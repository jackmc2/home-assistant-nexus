"""Optional fixed-time scheduler for Nexus presets."""
from __future__ import annotations

import asyncio
from datetime import time
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .coordinator import NexusCoordinator
from .schedule_policy import FixedSchedulePolicy

_LOGGER = logging.getLogger(__name__)


def parse_time(value: str | time) -> time:
    """Parse the stored HH:MM value used by config entries."""
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    return time.fromisoformat(str(value)).replace(second=0, microsecond=0)


class NexusFixedScheduler:
    """Apply presets at fixed local times and after reconnection."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, coordinator: NexusCoordinator, day_id: str, night_id: str, day_time: str | time, night_time: str | time) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.day_time = parse_time(day_time)
        self.night_time = parse_time(night_time)
        self.policy = FixedSchedulePolicy(day_id, night_id, self.day_time, self.night_time)
        self._subscriptions = []
        self._pending: str | None = None
        self._task: asyncio.Task | None = None
        self._stopped = False

    @callback
    def async_start(self) -> None:
        """Subscribe to both configured wall-clock transitions."""
        self._subscriptions.append(async_track_time_change(self.hass, self._day_change, hour=self.day_time.hour, minute=self.day_time.minute, second=0))
        self._subscriptions.append(async_track_time_change(self.hass, self._night_change, hour=self.night_time.hour, minute=self.night_time.minute, second=0))
        self._subscriptions.append(self.coordinator.async_add_listener(self._on_update))
        self._queue(self.policy.target(dt_util.now().time()))

    @callback
    def _day_change(self, _now) -> None:
        self._queue(self.policy.day_id)

    @callback
    def _night_change(self, _now) -> None:
        self._queue(self.policy.night_id)

    @callback
    def _on_update(self) -> None:
        if self.policy.observe_connection(self.coordinator.last_update_success):
            self._queue(self.policy.target(dt_util.now().time()))

    @callback
    def _queue(self, preset_id: str) -> None:
        if self._stopped or not self.coordinator.last_update_success:
            return
        self._pending = preset_id
        if self._task is None or self._task.done():
            self._task = self.entry.async_create_background_task(self.hass, self._apply_pending(), "Nexus RGB fixed-time preset", eager_start=False)

    async def _apply_pending(self) -> None:
        while not self._stopped and self._pending is not None:
            preset_id, self._pending = self._pending, None
            if not self.coordinator.last_update_success:
                continue
            try:
                await self.coordinator.async_select_preset_id(preset_id)
            except HomeAssistantError as exc:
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
