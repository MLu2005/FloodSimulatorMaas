"""
Simulation factory for the flood evacuation experiment runner.

build_simulation() assembles all components from a ScenarioConfig and returns
a ready-to-run SimulationEngine. Used by ExperimentRunner.run_experiment()
to avoid duplicating wiring logic across experiments.

Deferred (v2 scope):
- Parallel-safe deep-copy of network for multi-process runs
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.engine.simulation import SimulationEngine


def build_simulation(config: "ScenarioConfig", seed: int) -> "SimulationEngine":
    """Assemble a SimulationEngine from a ScenarioConfig.

    Args:
        config: Fully-specified ScenarioConfig for this run.
        seed: Random seed (used for stochastic hazard generation).

    Returns:
        SimulationEngine ready to call .run() on.
    """
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.engine.simulation import SimulationEngine
    from flood_evac.hazard import build_hazard_schedule
    from flood_evac.network.loader import CanonicalNetwork
    from flood_evac.network.state import NetworkState
    from flood_evac.routing.factory import build_router

    # 1. Load canonical network
    canonical = CanonicalNetwork(
        nodes_path=config.network.nodes_path,
        edges_path=config.network.edges_path,
    )

    # 2. Build mutable network state
    network_state = NetworkState(canonical)

    # 3. Get edge IDs for stochastic hazard generation
    canonical_edge_ids = [
        data["edge_id"]
        for _, _, data in canonical.graph.edges(data=True)
        if "edge_id" in data
    ]

    # 4. Build hazard schedule (deterministic or stochastic per HAZ-05)
    hazard_schedule = build_hazard_schedule(
        config.hazard, config.simulation, canonical_edge_ids, seed=seed
    )

    # 5. Build demand layer (DemandLayer accepts DemandConfig, BehaviorConfig, seed)
    demand_layer = DemandLayer(config.demand, config.behavior, seed=seed)

    # 6. Build routing policy via existing routing factory
    router = build_router(config.routing, tick_duration_sec=config.simulation.tick_duration_sec)

    # 7. Build movement engine
    movement_engine = MovementEngine(network_state, config.simulation)

    # 8. Apply pre-simulation structural interventions (capacity additions, emergency links)
    if config.interventions.capacity_additions or config.interventions.emergency_links:
        network_state.apply_intervention(config.interventions)

    return SimulationEngine(
        config=config.simulation,
        network_state=network_state,
        hazard_schedule=hazard_schedule,
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=config.network.exit_node_ids,
        intervention_schedule=config.intervention_schedule,
    )


def _build_router(config: "ScenarioConfig"):
    """Build routing policy from config strategy string.

    Delegates to the existing routing factory for consistent router construction.
    """
    from flood_evac.routing.factory import build_router
    return build_router(config.routing, tick_duration_sec=config.simulation.tick_duration_sec)
