"""
Pure dataclass domain models for the flood evacuation simulation engine

Uses only the Python standard library
"""
from dataclasses import dataclass, field
from enum import Enum, auto


class PacketStatus(Enum):
    """Lifecycle state of a vehicle packet

    Valid state transitions:
    - WAITING     -> AT_NODE: departure_tick has been reached; packet placed at origin node
    - AT_NODE     -> IN_TRANSIT: packet begins traversing an outgoing edge
    - IN_TRANSIT  -> IN_QUEUE: destination edge is at capacity; packet queues at edge exit
    - IN_TRANSIT  -> EVACUATED: packet reaches an exit node while traversing
    - IN_QUEUE    -> IN_TRANSIT: queue clears; packet resumes movement
    - IN_QUEUE    -> EVACUATED: exit node is reachable from queue position
    - any non-terminal -> TRAPPED: no feasible path to any exit node exists

    Terminal states: EVACUATED, TRAPPED (no further transitions)
    """

    WAITING = auto()
    AT_NODE = auto()
    IN_TRANSIT = auto()
    IN_QUEUE = auto()
    EVACUATED = auto()
    TRAPPED = auto()


@dataclass
class Packet:
    """Mesoscopic vehicle group moving through the road network

    num_vehicles represents a grouped set of vehicles for capacity calculations
    route is a list of node IDs from current_node_id to the exit node
    current_node_id is None until the packet departs (status transitions from WAITING to AT_NODE)

    TODO (for later):
    - num_people field for people-based metrics (v2 scope)
    - Heterogeneous vehicle knowledge classes (v2 scope)
    """

    packet_id: int
    origin_node_id: int
    num_vehicles: int
    departure_tick: int
    status: PacketStatus = PacketStatus.WAITING
    current_node_id: int | None = None
    route: list[int] = field(default_factory=list)


@dataclass
class Agent:
    """A boundedly rational evacuee agent with heterogeneous behavioral properties

    Extends the packet concept with individual behavioral attributes
    that influence routing decisions and departure timing. In homogeneous mode,
    all agents receive identical default parameters. In heterogeneous mode,
    the DemandLayer assigns stochastic behavioral properties

    Fields:
        agent_id: Unique identifier
        origin_node_id: Starting node for this agent
        num_vehicles: Number of vehicles this agent represents (mesoscopic grouping)
        departure_tick: Base departure tick before delay is applied
        departure_delay: Additional delay in ticks (0 for immediate departure)
        compliance_rate: Probability agent follows official routing [0.0-1.0]
        information_access: Fraction of road status visible to this agent [0.0-1.0]
        rerouting_willingness: Probability agent accepts a reroute [0.0-1.0]
        status: Current lifecycle state
        current_node_id: Current position (None until departed)
        route: Assigned route as list of node IDs
    """

    agent_id: int
    origin_node_id: int
    num_vehicles: int
    departure_tick: int
    departure_delay: int = 0
    compliance_rate: float = 1.0
    information_access: float = 1.0
    rerouting_willingness: float = 1.0
    status: PacketStatus = PacketStatus.WAITING
    current_node_id: int | None = None
    route: list[int] = field(default_factory=list)
    arrival_tick: int | None = None


@dataclass
class TickSnapshot:
    """Aggregate packet counts by PacketStatus at a single simulation tick

    All counts are vehicle-packet counts, not individual vehicle counts 
    multiply by num_vehicles for vehicle-level metrics
    """

    tick: int
    waiting: int
    at_node: int
    in_transit: int
    in_queue: int
    evacuated: int
    trapped: int


@dataclass
class AgentResult:
    """Per-agent outcome record for post-run analysis and agents.csv export.

    Fields:
        agent_id: Unique agent identifier
        origin_node: Starting node ID
        departure_tick: Base departure tick (before delay)
        arrival_tick: Tick when agent reached exit (None if TRAPPED)
        status: Terminal status (EVACUATED or TRAPPED)
        route_length_m: Total planned route length in meters
        travel_time_sec: Wall-clock travel time in seconds (None if TRAPPED)
        exposure_ticks: Number of ticks spent on flood-affected edges
    """

    agent_id: int
    origin_node: int
    departure_tick: int
    arrival_tick: int | None
    status: PacketStatus
    route_length_m: float
    travel_time_sec: float | None
    exposure_ticks: int


@dataclass
class SimulationResult:
    """Full output of a completed simulation run

    clearance_time is the tick when the last packet was evacuated (None if not all evacuated)
    bottleneck_edges is an ordered list of edge_ids ranked by maximum queue length observed
    across all ticks
    agent_exposure maps agent_id -> number of ticks the agent spent traversing a
    closed or flood-affected edge
    """

    snapshots: list[TickSnapshot] = field(default_factory=list)
    clearance_time: int | None = None
    total_evacuated: int = 0
    total_trapped: int = 0
    mean_travel_time: float | None = None
    bottleneck_edges: list[int] = field(default_factory=list)
    agent_exposure: dict[int, int] = field(default_factory=dict)
    per_agent: list[AgentResult] = field(default_factory=list)
