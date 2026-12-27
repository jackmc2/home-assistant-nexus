"""Pure policy for optional dawn/dusk preset switching."""
from dataclasses import dataclass
from datetime import time


@dataclass(slots=True)
class SolarSchedulePolicy:
    """Use stable preset IDs, and react only to connection transitions."""

    day_id: str
    night_id: str
    connected: bool = False

    def target(self, *, daylight: bool) -> str:
        """Choose the user-configured profile for the current solar phase."""
        return self.day_id if daylight else self.night_id

    def observe_connection(self, connected: bool) -> bool:
        """Return true on initial availability or a genuine reconnection only."""
        reconnected = connected and not self.connected
        self.connected = connected
        return reconnected


@dataclass(slots=True)
class FixedSchedulePolicy:
    """Choose day/night presets from two local wall-clock times."""

    day_id: str
    night_id: str
    day_time: time
    night_time: time
    connected: bool = False

    @staticmethod
    def _minutes(value: time) -> int:
        return value.hour * 60 + value.minute

    def target(self, now: time) -> str:
        """Return the active preset, including schedules crossing midnight."""
        current = self._minutes(now)
        day = self._minutes(self.day_time)
        night = self._minutes(self.night_time)
        if day < night:
            return self.day_id if day <= current < night else self.night_id
        if day > night:
            return self.day_id if current >= day or current < night else self.night_id
        return self.day_id

    def observe_connection(self, connected: bool) -> bool:
        """Return true on initial availability or a genuine reconnection."""
        reconnected = connected and not self.connected
        self.connected = connected
        return reconnected
