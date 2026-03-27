"""
Demand layer for the flood evacuation simulation engine.

DemandLayer is the single owner of all Agent objects for a simulation run.
It creates agents from DemandConfig and BehaviorConfig at startup and manages
their lifecycle through status transitions enforced against VALID_TRANSITIONS.

Integration points:
- SimulationKernel calls tick_depart() each tick to activate departing agents.
- MovementEngine calls set_status() to advance agents through the state machine.
- MetricsCollector reads all_agents and agents_by_status() for aggregation.
- RoutingPolicy reads agent.compliance_rate and agent.information_access.
- MovementEngine reads agent.rerouting_willingness for reroute acceptance.
"""
from __future__ import annotations

import math
import random

from flood_evac.config.models import BehaviorConfig, DemandConfig
from flood_evac.models.data import Agent, PacketStatus

VALID_TRANSITIONS: dict[PacketStatus, frozenset[PacketStatus]] = {
    PacketStatus.WAITING:    frozenset({PacketStatus.AT_NODE, PacketStatus.TRAPPED}),
    PacketStatus.AT_NODE:    frozenset({PacketStatus.IN_TRANSIT, PacketStatus.TRAPPED}),
    PacketStatus.IN_TRANSIT: frozenset({PacketStatus.IN_QUEUE, PacketStatus.EVACUATED, PacketStatus.TRAPPED}),
    PacketStatus.IN_QUEUE:   frozenset({PacketStatus.IN_TRANSIT, PacketStatus.EVACUATED, PacketStatus.TRAPPED}),
    PacketStatus.EVACUATED:  frozenset(),
    PacketStatus.TRAPPED:    frozenset(),
}


def _sample_behavior(behavior: BehaviorConfig, rng: random.Random) -> dict:
    """Sample per-agent behavioral properties from BehaviorConfig.

    In homogeneous mode, returns the config's baseline values unchanged.
    In heterogeneous mode, samples stochastically using the provided seeded
    random.Random instance.

    Args:
        behavior: BehaviorConfig with mode and distribution parameters.
        rng: Seeded random.Random instance for reproducible sampling.

    Returns:
        Dict with keys: departure_delay, compliance_rate, information_access,
        rerouting_willingness.
    """
    if behavior.mode == "homogeneous":
        delay = 0
        if behavior.departure_delay_distribution != "none":
            delay = behavior.departure_delay_max_ticks
        return {
            "departure_delay": delay,
            "compliance_rate": behavior.compliance_rate,
            "information_access": behavior.information_access,
            "rerouting_willingness": behavior.rerouting_willingness,
        }

    # Heterogeneous mode: stochastic sampling
    max_delay = behavior.departure_delay_max_ticks

    if behavior.departure_delay_distribution == "none" or max_delay == 0:
        departure_delay = 0
    elif behavior.departure_delay_distribution == "uniform":
        departure_delay = rng.randint(0, max_delay)
    else:  # "normal"
        mean = max_delay / 2.0
        std = max_delay / 6.0
        raw = rng.gauss(mean, std)
        departure_delay = int(max(0, min(max_delay, round(raw))))

    def _clamp_uniform(baseline: float) -> float:
        return max(0.0, min(1.0, rng.uniform(0.0, baseline * 2.0)))

    return {
        "departure_delay": departure_delay,
        "compliance_rate": _clamp_uniform(behavior.compliance_rate),
        "information_access": _clamp_uniform(behavior.information_access),
        "rerouting_willingness": _clamp_uniform(behavior.rerouting_willingness),
    }


class DemandLayer:
    """Stateful manager for all Agent objects in a simulation run.

    Creates one Agent per DemandEntry at construction. Agents begin with
    status WAITING. Behavioral properties (departure_delay, compliance_rate,
    information_access, rerouting_willingness) are assigned from BehaviorConfig
    — identically in homogeneous mode, stochastically in heterogeneous mode.

    Parameters:
        config: DemandConfig containing DemandEntry objects with origin nodes,
                vehicle counts, and base departure ticks.
        behavior: BehaviorConfig controlling mode and behavioral distributions.
                  Defaults to homogeneous mode with all properties at 1.0.
        seed: Random seed for reproducible heterogeneous property assignment.
              Must match ScenarioConfig.seed.

    Attributes:
        _agents: Internal list of all Agent objects.
    """

    def __init__(
        self,
        config: DemandConfig,
        behavior: BehaviorConfig | None = None,
        seed: int = 42,
    ) -> None:
        """Create one Agent per DemandEntry, all in WAITING status.

        In homogeneous mode, all agents receive the exact BehaviorConfig baseline
        values. In heterogeneous mode, each agent receives stochastically sampled
        values using a seeded random.Random instance.

        Args:
            config: DemandConfig with a (possibly empty) list of DemandEntry objects.
            behavior: BehaviorConfig. If None, defaults to homogeneous mode with
                      all properties at 1.0.
            seed: Random seed for heterogeneous mode reproducibility.
        """
        if behavior is None:
            behavior = BehaviorConfig()
        rng = random.Random(seed)
        self._agents: list[Agent] = [
            Agent(
                agent_id=idx,
                origin_node_id=entry.origin_node_id,
                num_vehicles=entry.num_vehicles,
                departure_tick=entry.departure_tick,
                **_sample_behavior(behavior, rng),
            )
            for idx, entry in enumerate(config.entries)
        ]

    @property
    def all_agents(self) -> list[Agent]:
        """Read-only access to the full agent list.

        Returns a shallow copy to prevent external callers from modifying
        the internal list. Individual Agent objects are still mutable.

        Returns:
            A list of all Agent objects managed by this layer.
        """
        return list(self._agents)

    def tick_depart(self, tick: int) -> list[Agent]:
        """Activate all WAITING agents whose effective departure tick matches tick.

        Effective departure tick = departure_tick + departure_delay.
        For each matching agent: sets status to AT_NODE and sets
        current_node_id to the agent's origin_node_id.

        Args:
            tick: The current simulation tick (0-indexed, >= 0).

        Returns:
            List of Agent objects activated at this tick (may be empty).
        """
        activated: list[Agent] = []
        for a in self._agents:
            if a.status == PacketStatus.WAITING and a.departure_tick + a.departure_delay == tick:
                a.status = PacketStatus.AT_NODE
                a.current_node_id = a.origin_node_id
                activated.append(a)
        return activated

    def set_status(self, agent: Agent, new_status: PacketStatus) -> None:
        """Transition an agent to a new status, enforcing VALID_TRANSITIONS.

        Args:
            agent: The Agent object to update.
            new_status: The target PacketStatus to transition to.

        Raises:
            ValueError: If the transition from agent.status to new_status is
                        not in VALID_TRANSITIONS.
        """
        allowed = VALID_TRANSITIONS[agent.status]
        if new_status not in allowed:
            raise ValueError(
                f"Invalid transition for agent {agent.agent_id}: "
                f"{agent.status.name} -> {new_status.name}"
            )
        agent.status = new_status

    def all_terminal(self) -> bool:
        """Return True if every agent has reached a terminal state.

        Terminal states are EVACUATED and TRAPPED. Returns True for an empty
        agent list (vacuous truth — no pending agents remain).

        Returns:
            True if all agents are EVACUATED or TRAPPED; False otherwise.
        """
        terminal = {PacketStatus.EVACUATED, PacketStatus.TRAPPED}
        return all(a.status in terminal for a in self._agents)

    def agents_by_status(self, *statuses: PacketStatus) -> list[Agent]:
        """Return all agents whose current status matches any of the given statuses.

        Args:
            *statuses: One or more PacketStatus values to filter by.

        Returns:
            List of Agent objects whose status is in the provided statuses.
        """
        status_set = set(statuses)
        return [a for a in self._agents if a.status in status_set]

    # --- Deprecated aliases (will be removed in v2) ---
    @property
    def all_packets(self) -> list[Agent]:  # type: ignore[override]
        """Deprecated: use all_agents."""
        return self.all_agents

    def packets_by_status(self, *statuses: PacketStatus) -> list[Agent]:
        """Deprecated: use agents_by_status."""
        return self.agents_by_status(*statuses)
