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


# contributor: Omar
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
    canonical_node_ids = [int(node_id) for node_id in canonical.graph.nodes()]
    origin_node_ids = [entry.origin_node_id for entry in config.demand.entries]
    for group in config.demand.generated:
        if group.mode == "weighted_nodes":
            origin_node_ids.extend(origin.node_id for origin in group.origins)
        elif isinstance(group.candidate_nodes, list):
            origin_node_ids.extend(group.candidate_nodes)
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
        config.hazard, config.simulation, canonical_edge_ids, seed=seed,
        canonical_network=canonical
    )
    if config.hazard.stochastic is not None:
        _log_stochastic_hazard_diagnostics(
            canonical=canonical,
            events=hazard_schedule.all_events(),
            origin_node_ids=origin_node_ids,
            exit_node_ids=config.network.exit_node_ids,
        )

    # 5) Build demand layer
    demand_layer = DemandLayer(
        config.demand,
        config.behavior,
        seed=seed,
        candidate_node_ids=canonical_node_ids,
        exit_node_ids=config.network.exit_node_ids,
    )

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
            demand_layer=demand_layer,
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
        output_config=config.output,
        ambulance_manager=ambulance_manager,  # End of Written by Alexander
    )


def _log_stochastic_hazard_diagnostics(
    *,
    canonical,
    events,
    origin_node_ids: list[int],
    exit_node_ids: list[int],
) -> None:
    """Print compact stochastic hazard diagnostics for batch logs."""
    import networkx as nx

    from flood_evac.config.models import ImpactType
    from flood_evac.hazard.stochastic import summarize_events

    summary = summarize_events(events)
    edge_to_key = {
        int(data["edge_id"]): (u, v, key)
        for u, v, key, data in canonical.graph.edges(keys=True, data=True)
        if "edge_id" in data
    }
    exit_nodes = set(int(node_id) for node_id in exit_node_ids)
    closed_edge_ids = {
        int(event.edge_id)
        for event in events
        if event.impact == ImpactType.CLOSED
    }
    affected_exit_events = [
        event.edge_id
        for event in events
        if event.edge_id in edge_to_key
        and (
            edge_to_key[int(event.edge_id)][0] in exit_nodes
            or edge_to_key[int(event.edge_id)][1] in exit_nodes
        )
    ]

    graph = canonical.graph.copy()
    for edge_id in closed_edge_ids:
        edge_key = edge_to_key.get(edge_id)
        if edge_key is None:
            continue
        u, v, key = edge_key
        if graph.has_edge(u, v, key):
            graph.remove_edge(u, v, key)

    unique_origins = sorted(set(int(node_id) for node_id in origin_node_ids))
    unreachable_origins = []
    for origin in unique_origins:
        if origin not in graph:
            unreachable_origins.append(origin)
            continue
        if not any(exit_id in graph and nx.has_path(graph, origin, exit_id) for exit_id in exit_nodes):
            unreachable_origins.append(origin)

    print(
        (
            "[stochastic hazard] "
            f"events={summary['events']} unique_edges={summary['unique_edges']} "
            f"impact_counts={summary['impact_counts']} "
            f"first_tick={summary['first_tick']} last_tick={summary['last_tick']} "
            f"closed_edges={len(closed_edge_ids)} "
            f"exit_incident_events={len(affected_exit_events)} "
            f"origins_unreachable_after_closures={len(unreachable_origins)}/{len(unique_origins)}"
        ),
        flush=True,
    )
    if unreachable_origins:
        print(
            f"[stochastic hazard] unreachable_origins_sample={unreachable_origins[:10]}",
            flush=True,
        )
