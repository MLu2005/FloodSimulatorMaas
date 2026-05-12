"""Hazard layer for the flood evacuation simulation engine.

Public API:
- EdgeState: per-edge runtime flood impact state
- NetworkState: mutable network state container (apply_event, get_edge_state)
- FloodScheduleManager: tick-indexed flood event store (get_events_at_tick)
- StochasticFloodGenerator: generates flood events from geographic susceptibility (HAZ-04)
- build_hazard_schedule: factory function for deterministic/stochastic toggle (HAZ-05)
"""
from flood_evac.hazard.schedule import FloodScheduleManager
from flood_evac.hazard.state import EdgeState, NetworkState
from flood_evac.hazard.stochastic import StochasticFloodGenerator

__all__ = [
    "EdgeState",
    "NetworkState",
    "FloodScheduleManager",
    "StochasticFloodGenerator",
    "build_hazard_schedule",
]


def build_hazard_schedule(
    hazard_config,  # HazardConfig — avoid circular import risk
    sim_config,     # SimulationConfig
    canonical_edge_ids: list[int],
    seed: int,
) -> FloodScheduleManager:
    """Factory: return a FloodScheduleManager using deterministic or stochastic events.

    HAZ-05 toggle:
    - hazard_config.stochastic is None  → deterministic path: use hazard_config.events
    - hazard_config.stochastic is not None → stochastic path: generate events from
      StochasticFloodGenerator using canonical_edge_ids and seed

    Args:
        hazard_config: HazardConfig with optional stochastic sub-config.
        sim_config: The SimulationConfig (tells us the max_ticks for scheduling).
        canonical_edge_ids: All edge IDs in the canonical network graph.
        seed: Random seed (forwarded to StochasticFloodGenerator).

    Returns:
        FloodScheduleManager ready for use in the simulation HAZARD phase.
    """
    if hazard_config.stochastic is None:
        return FloodScheduleManager(hazard_config.events)

    generator = StochasticFloodGenerator(hazard_config.stochastic, sim_config, seed)
    events = generator.generate(canonical_edge_ids)
    return FloodScheduleManager(events)
