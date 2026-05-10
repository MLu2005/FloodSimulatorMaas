"""
The Simulation Engine Factory

This wires together the massive hairball of components needed to run a single 
evacuation simulation based on a `ScenarioConfig`. It abstracts all the dependency 
injection away from the `ExperimentRunner` so we don't have to duplicate this 
setup code everywhere
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.engine.simulation import SimulationEngine


def build_simulation(config: "ScenarioConfig", seed: int) -> "SimulationEngine":
    """
    Builds the whole SimulationEngine stack from the ground up

    Args:
        config: The complete scenario configuration that dictates this run
        seed: The master RNG seed

    Returns:
        A completely wired up, ready to rock `SimulationEngine`
    """
    from flood_evac.ambulance.manager import AmbulanceManager
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.engine.simulation import SimulationEngine
    from flood_evac.hazard import build_hazard_schedule

    # Written by Alexander - AmbulanceManager integration
    from flood_evac.network.loader import CanonicalNetwork
    from flood_evac.network.state import NetworkState
    from flood_evac.routing.factory import build_router
    # End of Written by Alexander
    # 1) Load canonical network
    canonical = CanonicalNetwork(
        nodes_path=config.network.nodes_path,
        edges_path=config.network.edges_path,
    )
    canonical.validate_exits(config.network.exit_node_ids)
    origin_node_ids = [entry.origin_node_id for entry in config.demand.entries]
    canonical.validate_origins(origin_node_ids)

    # 2) Build mutable network state
    network_state = NetworkState(canonical)

    # 3) Get edge IDs for stochastic hazard generation
    canonical_edge_ids = [
        data["edge_id"]
        for _, _, data in canonical.graph.edges(data=True)
        if "edge_id" in data
    ]

    # 4) Build hazard schedule
    hazard_schedule = build_hazard_schedule(
        config.hazard, config.simulation, canonical_edge_ids, seed=seed
    )

    # 5) Build demand layer
    demand_layer = DemandLayer(config.demand, config.behavior, seed=seed)

    # 6) Build routing policy via existing routing factory
    router = build_router(config.routing, tick_duration_sec=config.simulation.tick_duration_sec)

    # 7) Build movement engine
    movement_engine = MovementEngine(network_state, config.simulation)

    # 8) Apply pre-simulation structural interventions (capacity additions, emergency links)
    if config.interventions.capacity_additions or config.interventions.emergency_links:
        network_state.apply_intervention(config.interventions)
    #  Written by Alexander
    # 9) Build ambulance manager for trapped agent evacuation
    ambulance_manager = None
    if config.ambulance.num_ambulances > 0:
        ambulance_manager = AmbulanceManager(
            config=config.ambulance,
            network_state=network_state,
            movement_engine=movement_engine,
            exit_node_ids=config.network.exit_node_ids,
            seed=seed + 1000,  # Separate seed from main simulation
        )

    return SimulationEngine(
        config=config.simulation,
        network_state=network_state,
        hazard_schedule=hazard_schedule,
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=config.network.exit_node_ids,
        intervention_schedule=config.intervention_schedule,
        ambulance_manager=ambulance_manager,  # End of Written by Alexander
    )


def _build_router(config: "ScenarioConfig"):
    """
    Helper to spin up the correct router class based on the config

    Just delegates down to the routing factory with the right simulation parameters
    """
    from flood_evac.routing.factory import build_router
    return build_router(config.routing, tick_duration_sec=config.simulation.tick_duration_sec)
