"""
The Demand Layer

The single source of truth for all agents in the simulation
It spins up the agents at the start using the configs and handles their entire 
lifecycle from WAITING to EVACUATED (or TRAPPED)

It hooks into almost everything:
- The SimulationEngine wakes up departing agents via `tick_depart()`
- The MovementEngine pushes them through status transitions via `set_status()`
- The MetricsCollector grabs headcount snapshots from here
- The routing layers read agents' personal behavior quirks (compliance, information access)
"""
from __future__ import annotations
from typing import Literal
import math
import random
from flood_evac.config.models import BehaviorConfig, DemandConfig, DemandEntry, GeneratedDemandConfig
from flood_evac.models.data import Agent, PacketStatus

VALID_TRANSITIONS: dict[PacketStatus, frozenset[PacketStatus]] = {
    PacketStatus.WAITING:    frozenset({PacketStatus.AT_NODE, PacketStatus.TRAPPED}),
    PacketStatus.AT_NODE:    frozenset({PacketStatus.IN_TRANSIT, PacketStatus.TRAPPED}),
    PacketStatus.IN_TRANSIT: frozenset({PacketStatus.IN_QUEUE, PacketStatus.EVACUATED, PacketStatus.TRAPPED}),
    PacketStatus.IN_QUEUE:   frozenset({PacketStatus.IN_TRANSIT, PacketStatus.EVACUATED, PacketStatus.TRAPPED}),
    PacketStatus.EVACUATED:  frozenset(),
    PacketStatus.TRAPPED:    frozenset(),
}

# writer: Omar
def _sample_departure_delay(behavior: BehaviorConfig, rng: random.Random) -> int:
    """Staggered departure delay following the configured response curve.

    Used in both homogeneous and heterogeneous mode. Departure *timing* is a
    population mobilization curve (when the evac order reaches a household), not
    a personal trait, so even homogeneous agents leave spread over the window
    instead of all at one synchronized tick. "normal" gives a bell-shaped
    mobilization curve; "uniform" a flat spread; "none" leaves everyone at 0.
    """
    max_delay = behavior.departure_delay_max_ticks
    dist = behavior.departure_delay_distribution
    if dist == "none" or max_delay == 0:
        return 0
    if dist == "uniform":
        return rng.randint(0, max_delay)
    # "normal": bell-shaped mobilization curve centered in the window
    mean = max_delay / 2.0
    std = max_delay / 6.0
    raw = rng.gauss(mean, std)
    return int(max(0, min(max_delay, round(raw))))


# writer: Omar
def _sample_around(baseline: float, rng: random.Random, concentration: float = 4.0) -> float:
    """Sample a trait in [0,1] with mean == baseline, no pile-up at the bounds.

    Replaces the old uniform(0, 2*baseline)+clamp, which for baseline > 0.5
    piled mass at 1.0 and pulled the realized mean above baseline. A Beta with
    alpha = baseline*k, beta = (1-baseline)*k has mean exactly baseline.
    """
    b = max(0.0, min(1.0, baseline))
    if b <= 0.0:
        return 0.0
    if b >= 1.0:
        return 1.0
    return rng.betavariate(b * concentration, (1.0 - b) * concentration)


# contributor: Omar
def _sample_behavior(behavior: BehaviorConfig, rng: random.Random) -> dict:
    """
    Roll the dice to give an agent their personal behavioral traits

    If we're running simple homogeneous mode, everyone gets the exact baseline values
    If we're in heterogeneous mode, we sample from normal or uniform distributions 
    so every agent behaves a bit differently (some are stubborn, some are slow to leave, etc)

    Args:
        behavior: The config defining how wide our trait distributions are
        rng: The seeded random generator so agent behavior is consistently distinct

    Returns:
        A dictionary containing their generated personality traits
    """
    if behavior.mode == "homogeneous":
        # Traits are identical, but departure timing still follows the
        # population response curve so agents do not all leave on one tick.
        delay = _sample_departure_delay(behavior, rng)
        return {
            "departure_delay": delay,
            "compliance_rate": behavior.compliance_rate,
            "information_access": behavior.information_access,
            "information_lag_ticks": behavior.information_lag_ticks,
            "rerouting_willingness": behavior.rerouting_willingness,
            # Written by Alexander
            "vehicle_type": "car",
            "risk_tolerance": behavior.risk_tolerance_baseline,
            "max_flood_depth_crossable": behavior.max_flood_depth_crossable_baseline,
            "evacuation_order_adherence": behavior.evacuation_order_adherence_baseline,
            # Routing/local-knowledge traits by Michael
            "local_knowledge": behavior.local_knowledge_baseline,
            "known_exit_count": behavior.known_exit_count_baseline,
            "lookahead_edges": behavior.lookahead_edges_baseline,
            "route_discovery_mode": behavior.route_discovery_mode,
            "route_discovery_delay_ticks": behavior.route_discovery_delay_ticks_baseline,
            # End of routing/local-knowledge traits by Michael
            "panic_level": behavior.panic_level_baseline,
            "household_size": 1,
        # End of Written by Alexander
        }

    # Heterogeneous mode: stochastic sampling
    departure_delay = _sample_departure_delay(behavior, rng)

    # contributor: Omar
    def _clamp_uniform(baseline: float) -> float:
        """Sample around baseline with mean == baseline (Beta, no bound pile-up)"""
        return _sample_around(baseline, rng)

# Written by Alexander

    def _sample_vehicle_type() -> Literal["car", "truck", "bus", "emergency"]:
        """Sample vehicle type from the configured distribution"""
        dist = behavior.vehicle_type_distribution
        roll = rng.random()
        cumulative = 0.0
        for vtype, fraction in dist.items():
            cumulative += fraction
            if roll < cumulative:
                return vtype
        return "car"

    def _sample_household_size() -> int:
        """Sample household size from the configured distribution"""
        dist = behavior.household_size_distribution
        roll = rng.random()
        cumulative = 0.0
        for size, fraction in dist.items():
            cumulative += fraction
            if roll < cumulative:
                return size
        return 1

    def _compute_panic_level(household_size: int) -> float:
        """Compute panic_level based on household composition"""
        base_panic = behavior.panic_level_baseline
        
        if household_size == 1:
            modifier = behavior.panic_modifier_solo
        elif household_size >= behavior.family_with_children_threshold:
            modifier = behavior.panic_modifier_family_with_children
        elif household_size == behavior.elderly_couple_threshold:
            modifier = behavior.panic_modifier_elderly_couple
        else:
            modifier = 0.0
        
        return max(0.0, min(1.0, base_panic + modifier))

    # Sample household_size FIRST (needed for panic_level calculation)
    household_size: int = _sample_household_size()
    
    # Compute panic_level based on household composition
    panic_level: float = _compute_panic_level(household_size)
    
    # Sample vehicle type
    vehicle_type: Literal["car", "truck", "bus", "emergency"] = _sample_vehicle_type()

    # Vehicle-type dependent flood depth crossing ability. A truck fords deeper
    # water than a car; the crossable depth is keyed off vehicle_type (with a
    # small spread), not a single population baseline. Matters now that flood
    # depth drives routing (§4.1).
    default_flood_depths = {
        "car": 0.3,
        "truck": 0.5,
        "bus": 0.4,
        "emergency": 1.0,
    }
    base_depth = default_flood_depths.get(
        vehicle_type, behavior.max_flood_depth_crossable_baseline
    )
    # End of Written by Alexander

    return {
        "departure_delay": departure_delay,
        "compliance_rate": _clamp_uniform(behavior.compliance_rate),
        "information_access": _clamp_uniform(behavior.information_access),
        "information_lag_ticks": behavior.information_lag_ticks,
        "rerouting_willingness": _clamp_uniform(behavior.rerouting_willingness),
        "vehicle_type": vehicle_type,
        "risk_tolerance": _clamp_uniform(behavior.risk_tolerance_baseline),
        "max_flood_depth_crossable": max(
            0.0,
            min(1.5, rng.uniform(base_depth * 0.85, base_depth * 1.15))
        ),
        "evacuation_order_adherence": _clamp_uniform(behavior.evacuation_order_adherence_baseline),
        # Routing/local-knowledge traits by Michael
        "local_knowledge": _clamp_uniform(behavior.local_knowledge_baseline),
        "known_exit_count": behavior.known_exit_count_baseline,
        "lookahead_edges": behavior.lookahead_edges_baseline,
        "route_discovery_mode": behavior.route_discovery_mode,
        "route_discovery_delay_ticks": behavior.route_discovery_delay_ticks_baseline,
        # End of routing/local-knowledge traits by Michael
        "panic_level": panic_level,  # DEPENDENT ON household_size
        "household_size": household_size,
    }


def _expand_generated_group(
    group: GeneratedDemandConfig,
    rng: random.Random,
    candidate_node_ids: list[int] | None,
    exit_node_ids: list[int] | None,
) -> list[DemandEntry]:
    """Expand one generated demand group into regular DemandEntry objects."""
    if group.mode == "weighted_nodes":
        nodes = [origin.node_id for origin in group.origins]
        weights = [origin.weight for origin in group.origins]
        sampled_nodes = rng.choices(nodes, weights=weights, k=group.num_agents)
    elif group.mode == "spatial_random":
        candidates = _spatial_random_candidates(
            group=group,
            candidate_node_ids=candidate_node_ids,
            exit_node_ids=exit_node_ids,
        )
        sampled_nodes = [rng.choice(candidates) for _ in range(group.num_agents)]
    else:
        raise ValueError(f"Unsupported generated demand mode: {group.mode!r}")

    return [
        DemandEntry(
            origin_node_id=int(node_id),
            num_vehicles=group.num_vehicles_per_agent,
            departure_tick=group.departure_tick,
        )
        for node_id in sampled_nodes
    ]


def _spatial_random_candidates(
    group: GeneratedDemandConfig,
    candidate_node_ids: list[int] | None,
    exit_node_ids: list[int] | None,
) -> list[int]:
    if isinstance(group.candidate_nodes, list):
        return [int(node_id) for node_id in group.candidate_nodes]

    if group.candidate_nodes != "all_non_exit_nodes":
        raise ValueError(f"Unsupported candidate_nodes value: {group.candidate_nodes!r}")
    if candidate_node_ids is None:
        raise ValueError(
            "spatial_random demand with candidate_nodes='all_non_exit_nodes' "
            "requires candidate_node_ids from the network"
        )

    exits = {int(node_id) for node_id in (exit_node_ids or [])}
    candidates = sorted(int(node_id) for node_id in candidate_node_ids if int(node_id) not in exits)
    if not candidates:
        raise ValueError("spatial_random generated demand has no candidate origin nodes")
    return candidates


def expand_demand_entries(
    config: DemandConfig,
    *,
    seed: int,
    candidate_node_ids: list[int] | None = None,
    exit_node_ids: list[int] | None = None,
) -> list[DemandEntry]:
    """Return explicit plus generated demand entries in deterministic order."""
    entries = list(config.entries)
    if not config.generated:
        return entries

    origin_rng = random.Random(seed + 7919)
    for group in config.generated:
        entries.extend(
            _expand_generated_group(
                group=group,
                rng=origin_rng,
                candidate_node_ids=candidate_node_ids,
                exit_node_ids=exit_node_ids,
            )
        )
    return entries


class DemandLayer:
    """
    Manages the entire population of agents for the simulation

    When initialized, it creates one Agent per `DemandEntry` from the config
    Everyone starts out WAITING. We also roll their behavioral stats right away 
    based on the `BehaviorConfig`

    Parameters:
        config: The raw demand configurations (who, where, and when)
        behavior: How they act (homogeneous vs heterogeneous). If omitted, 
                  we assume everyone acts perfectly identical (homogeneous, 1.0 traits)
        seed: The main simulation seed to make sure agent quirks are reproducible

    Attributes:
        _agents: Our internal roster of every single agent
    """

    # writer: Omar
    def __init__(
        self,
        config: DemandConfig,
        behavior: BehaviorConfig | None = None,
        seed: int = 42,
        candidate_node_ids: list[int] | None = None,
        exit_node_ids: list[int] | None = None,
    ) -> None:
        """
        Build the agent roster. We create one Agent for every demand entry
        
        Depending on the mode, they either all act the same or get randomized 
        behavior traits. Everyone starts in the WAITING status

        Args:
            config: The demand entries
            behavior: The behavioral bound
            seed: The RNG seed to use for trait generation.
        """
        if behavior is None:
            behavior = BehaviorConfig()
        rng = random.Random(seed)
        entries = expand_demand_entries(
            config,
            seed=seed,
            candidate_node_ids=candidate_node_ids,
            exit_node_ids=exit_node_ids,
        )
        self._agents: list[Agent] = [
            Agent(
                agent_id=idx,
                origin_node_id=entry.origin_node_id,
                num_vehicles=entry.num_vehicles,
                departure_tick=entry.departure_tick,
                **_sample_behavior(behavior, rng),
            )
            for idx, entry in enumerate(entries)
        ]

    @property
    # writer: Omar
    def all_agents(self) -> list[Agent]:
        """Read-only access to the full agent list

        Returns a shallow copy to prevent external callers from modifying
        the internal list. Individual Agent objects are still mutable

        Returns:
            A list of all Agent objects managed by this layer
        """
        return list(self._agents)

    # writer: Omar
    def tick_depart(self, tick: int) -> list[Agent]:
        """
        Wake up any agents who need to depart right now

        We check their baseline departure tick plus any personal delay they rolled.
        If it's go-time, they switch to AT_NODE and are dropped at their origin

        Args:
            tick: The current clock tick

        Returns:
            A list of the newly spawned agents (could be empty)
        """
        activated: list[Agent] = []
        for a in self._agents:
            if a.status == PacketStatus.WAITING and a.departure_tick + a.departure_delay == tick:
                a.status = PacketStatus.AT_NODE
                a.current_node_id = a.origin_node_id
                activated.append(a)
        return activated

    # writer: Omar
    def set_status(self, agent: Agent, new_status: PacketStatus) -> None:
        """
        Safely move an agent from their current status to a new one

        This checks our `VALID_TRANSITIONS` state machine to make sure we aren't 
        doing something illegal (like marking an EVACUATED agent IN_TRANSIT)

        Args:
            agent: The agent to move
            new_status: Where they are going next

        Raises:
            ValueError: If the jump isn't allowed by our state machine
        """
        allowed = VALID_TRANSITIONS[agent.status]
        if new_status not in allowed:
            raise ValueError(
                f"Invalid transition for agent {agent.agent_id}: "
                f"{agent.status.name} -> {new_status.name}"
            )
        agent.status = new_status

    # writer: Omar
    def all_terminal(self) -> bool:
        """
        Check if the simulation is over

        It's only over when every single agent is either EVACUATED or TRAPPED
        (If we have zero agents, we just return True)
        """
        terminal = {PacketStatus.EVACUATED, PacketStatus.TRAPPED}
        return all(a.status in terminal for a in self._agents)

    # contributor: Omar
    def agents_by_status(self, *statuses: PacketStatus) -> list[Agent]:
        """Return all agents whose current status matches any of the given statuses

        Args:
            *statuses: One or more PacketStatus values to filter by

        Returns:
            List of Agent objects whose status is in the provided statuses
        """
        status_set = set(statuses)
        return [a for a in self._agents if a.status in status_set]

#Written by Alexander
