"""Pure policy for optional dawn/dusk preset switching."""
from dataclasses import dataclass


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
