"""
Flood schedule management for the flood evacuation simulation engine.

FloodScheduleManager indexes flood events by tick at construction time,
enabling O(1) lookup per tick during simulation. The simulation kernel
calls get_events_at_tick() in the HAZARD phase and passes each returned
FloodEvent to NetworkState.apply_event().

Edge ID cross-validation against the canonical network graph is planned for later
to SimulationEngine.run() (the config layer does not know the network).

Future improvement:
- Streaming/incremental event loading
- Reversal/recovery events
"""
from collections import defaultdict

from flood_evac.config.models import FloodEvent


class FloodScheduleManager:
    """Stores and indexes flood events for efficient per-tick lookup.

    Constructed from a list of FloodEvent objects (sourced from HazardConfig.events).
    Events are indexed by tick at construction time — iteration at simulation
    runtime is O(1) per tick.

    Usage by simulation kernel (HAZARD phase):
        events = schedule_manager.get_events_at_tick(current_tick)
        for event in events:
            network_state.apply_event(event)
    """

    def __init__(self, events: list[FloodEvent]) -> None:
        """Index events by tick.

        Args:
            events: List of FloodEvent objects from HazardConfig.events.
                    May be empty (no flood events = baseline simulation).
        """
        self._by_tick: dict[int, list[FloodEvent]] = defaultdict(list)
        for event in events:
            self._by_tick[event.tick].append(event)

    def get_events_at_tick(self, tick: int) -> list[FloodEvent]:
        """Return all flood events scheduled for the given tick.

        Returns an empty list if no events are scheduled at this tick.
        Events returned here have persistent effect — the caller is
        responsible for applying them to NetworkState exactly once.

        Args:
            tick: The simulation tick to query (0-indexed, >= 0).

        Returns:
            List of FloodEvent objects scheduled at this tick (may be empty).
        """
        return list(self._by_tick[tick])
