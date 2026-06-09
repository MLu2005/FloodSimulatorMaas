"""
The Flood Schedule Manager

This acts as the timeline for all incoming flood events. When it boots up, 
it groups all the flood events by their scheduled tick. This means during the 
simulation loop, we can just do a fast O(1) lookup to find out what hazards 
are hitting the network right now

Note: We don't validate if the edge IDs actually exist during config loading. That check happens at runtime
"""
from collections import defaultdict

from flood_evac.config.models import FloodEvent


class FloodScheduleManager:
    """
    Holds onto all the flood events and doles them out tick by tick

    We build this by passing in the raw list of events from the config. It 
    shreds that list into a dictionary keyed by the tick number so the engine 
    can just ask "what's happening at tick 42?" and get an instant answer
    """

    # writer: Omar
    def __init__(self, events: list[FloodEvent]) -> None:
        """
        Set up the timeline

        Args:
            events: Every flood event planned for the scenario. Can be totally 
                    empty if we're just running a dry baseline
        """
        self._by_tick: dict[int, list[FloodEvent]] = defaultdict(list)
        for event in events:
            self._by_tick[event.tick].append(event)
        self._events = list(events)

    # writer: Omar
    def get_events_at_tick(self, tick: int) -> list[FloodEvent]:
        """
        Get the list of disasters scheduled for precisely this moment

        Events persist once applied, EXCEPT a RECOVERY event which reopens an
        edge later (flood recession), so closures are not permanent.

        Args:
            tick: Our current simulation clock

        Returns:
            A list of events (could be empty if nothing bad is happening right now)
        """
        return list(self._by_tick[tick])

    def all_events(self) -> list[FloodEvent]:
        """Return all scheduled events in generation order."""
        return list(self._events)
