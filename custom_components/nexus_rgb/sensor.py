"""Nexus version, current lighting effect, and preset schedule."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.sun import get_astral_event_next
from homeassistant.util import dt as dt_util

from . import NexusConfigEntry
from .const import (
    CONF_DAY_PRESET,
    CONF_DAY_TIME,
    CONF_NIGHT_PRESET,
    CONF_NIGHT_TIME,
    CONF_SCHEDULE_MODE,
    CONF_SOLAR_ENABLED,
    SCHEDULE_DISABLED,
    SCHEDULE_SOLAR,
)
from .entity import NexusEntity


async def async_setup_entry(hass: HomeAssistant, entry: NexusConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([
        NexusEffect(entry, "effect"),
        NexusVersion(entry, "version"),
        NexusSchedule(entry, "schedule"),
    ])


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


class NexusSchedule(NexusEntity, SensorEntity):
    """Expose the active schedule so dashboards and cards can describe it."""

    _attr_entity_category = EntityCategory.CONFIG

    async def async_added_to_hass(self) -> None:
        """Refresh the next solar transition when the sun entity changes."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(self.hass, ["sun.sun"], self._sun_changed)
        )

    @callback
    def _sun_changed(self, _event) -> None:
        self.async_write_ha_state()

    @property
    def _mode(self) -> str:
        options = self._entry.options
        mode = options.get(CONF_SCHEDULE_MODE)
        if mode is None:
            mode = SCHEDULE_SOLAR if options.get(CONF_SOLAR_ENABLED, False) else SCHEDULE_DISABLED
        return mode

    @property
    def native_value(self) -> str:
        return self._mode

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        options = self._entry.options
        data = self.coordinator.data
        preset_ids = {preset.option: preset.id for preset in data.presets} if data else {}
        labels = {preset.id: preset.option for preset in data.presets} if data else {}
        day_id = options.get(CONF_DAY_PRESET)
        night_id = options.get(CONF_NIGHT_PRESET)
        next_change, next_preset = self._next_change(day_id, night_id, labels)
        sun = self.hass.states.get("sun.sun")
        return {
            "mode": self._mode,
            "day_preset_id": day_id,
            "night_preset_id": night_id,
            "day_preset": labels.get(day_id, day_id),
            "night_preset": labels.get(night_id, night_id),
            "day_time": options.get(CONF_DAY_TIME),
            "night_time": options.get(CONF_NIGHT_TIME),
            "preset_ids": preset_ids,
            "next_change": next_change.isoformat() if next_change else None,
            "next_change_preset": next_preset,
            # Keep the raw solar values visible for troubleshooting a missing
            # next-change time without exposing credentials or remote data.
            "sun_available": sun is not None,
            "sun_next_rising": self._format_event(sun.attributes.get("next_rising")) if sun else None,
            "sun_next_setting": self._format_event(sun.attributes.get("next_setting")) if sun else None,
        }

    def _next_change(self, day_id: str | None, night_id: str | None, labels: dict[str, str]) -> tuple[datetime | None, str | None]:
        """Return the next scheduled transition and the preset it will select."""
        if self._mode == SCHEDULE_DISABLED:
            return None, None
        now = dt_util.now()
        if self._mode == SCHEDULE_SOLAR:
            sun = self.hass.states.get("sun.sun")
            candidates = []
            if sun is not None:
                # HA normally exposes rising/setting.  dawn/dusk are kept as
                # compatible fallbacks because some sun entity versions only
                # expose those attributes while they are initialising.
                for events, preset in (
                    (("next_rising", "next_dawn"), day_id),
                    (("next_setting", "next_dusk"), night_id),
                ):
                    for event in events:
                        change = self._parse_event(sun.attributes.get(event))
                        if change and change.tzinfo is None:
                            change = change.replace(tzinfo=now.tzinfo)
                        if change and change > now:
                            candidates.append((change, labels.get(preset, preset)))
                            break
            # The sun entity can briefly be unavailable during startup or
            # after a location change.  Calculate the same next events from
            # Home Assistant's configured location so the card still shows a
            # useful hour instead of silently omitting the line.
            if not candidates:
                for event, preset in (("sunrise", day_id), ("sunset", night_id)):
                    try:
                        change = get_astral_event_next(self.hass, event)
                    except (TypeError, ValueError):
                        continue
                    if change and change.tzinfo is None:
                        change = change.replace(tzinfo=now.tzinfo)
                    if change and change > now:
                        candidates.append((change, labels.get(preset, preset)))
            return min(candidates, key=lambda item: item[0]) if candidates else (None, None)

        def parse(value: object) -> datetime | None:
            if not value:
                return None
            try:
                parsed = time.fromisoformat(str(value))
            except ValueError:
                return None
            return now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)

        candidates = [
            (parse(self._entry.options.get(CONF_DAY_TIME)), day_id),
            (parse(self._entry.options.get(CONF_NIGHT_TIME)), night_id),
        ]
        future = [(change, preset) for change, preset in candidates if change and change > now]
        if not future:
            tomorrow = now + timedelta(days=1)
            future = [
                (tomorrow.replace(hour=change.hour, minute=change.minute, second=0, microsecond=0), preset)
                for change, preset in candidates if change
            ]
        if not future:
            return None, None
        change, preset = min(future, key=lambda item: item[0])
        return change, labels.get(preset, preset)

    @staticmethod
    def _parse_event(value: object) -> datetime | None:
        """Accept both HA datetime attributes and ISO strings."""
        if isinstance(value, datetime):
            return value
        if not value:
            return None
        return dt_util.parse_datetime(str(value))

    @classmethod
    def _format_event(cls, value: object) -> str | None:
        event = cls._parse_event(value)
        return event.isoformat() if event else None

