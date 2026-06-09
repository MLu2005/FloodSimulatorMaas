"""Hazard layer for the flood evacuation simulation engine.

Public API:
- FloodScheduleManager: tick-indexed flood event store (get_events_at_tick)
- StochasticFloodGenerator: generates flood events from geographic susceptibility (HAZ-04)
- build_hazard_schedule: factory function for deterministic/stochastic toggle (HAZ-05)

Also includes river_adjacent module for spatial cascade flood simulation:
- find_river_adjacent_edges: identify edges near water bodies
- calculate_propagation_distance: BFS from river-adjacent edges
- calculate_susceptibility: combined water proximity + elevation scoring
"""
from flood_evac.hazard.schedule import FloodScheduleManager
from flood_evac.hazard.stochastic import StochasticFloodGenerator

# Import river_adjacent module functions
from flood_evac.hazard.river_adjacent import (
    find_river_adjacent_edges,
    calculate_propagation_distance,
    calculate_susceptibility,
)

__all__ = [
    "FloodScheduleManager",
    "StochasticFloodGenerator",
    "build_hazard_schedule",
    # River-adjacent flood functions
    "find_river_adjacent_edges",
    "calculate_propagation_distance",
    "calculate_susceptibility",
]


# writer: Omar
def build_hazard_schedule(
    hazard_config,  # HazardConfig — avoid circular import risk
    sim_config,     # SimulationConfig
    canonical_edge_ids: list[int],
    seed: int,
    canonical_network=None,  # CanonicalNetwork — optional for river_adjacent mode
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
        canonical_network: Optional CanonicalNetwork for river-adjacent flood mode.

    Returns:
        FloodScheduleManager ready for use in the simulation HAZARD phase.
    """
    if hazard_config.stochastic is None:
        return FloodScheduleManager(hazard_config.events)

    generator = StochasticFloodGenerator(
        hazard_config.stochastic, sim_config, seed, canonical_network
    )
    events = generator.generate(canonical_edge_ids)
    return FloodScheduleManager(events)
