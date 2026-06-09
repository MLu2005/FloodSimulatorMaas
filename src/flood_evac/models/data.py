"""
Pure dataclass domain models for the flood evacuation simulation engine

Uses only the Python standard library
"""
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Literal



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
    information_lag_ticks: int = 0
    rerouting_willingness: float = 1.0

# Written by Alexadner
    vehicle_type: Literal["car", "truck", "bus", "emergency"] = "car"
    risk_tolerance: float = 0.5
    max_flood_depth_crossable: float = 0.3
    evacuation_order_adherence: float = 1.0
    # Routing/local-knowledge extensions by Michael
    local_knowledge: float = 0.3
    known_exit_count: int = 0
    known_exit_node_ids: list[int] = field(default_factory=list)
    lookahead_edges: int = 0
    route_discovery_mode: Literal[
        "fallback_full_graph",
        "delayed_global",
        "known_only",
    ] = "fallback_full_graph"
    route_discovery_delay_ticks: int = 0
    route_search_ticks: int = 0
    route_failure_count: int = 0
    initial_target_exit_node_id: int | None = None
    target_exit_node_id: int | None = None
    actual_exit_node_id: int | None = None
    reroute_count: int = 0
    last_reroute_reason: str = ""
    # End of routing/local-knowledge extensions by Michael
    panic_level: float = 0.2
    household_size: int = 1
#End of Written by Alexadner    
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
    """Per-agent outcome recorded after simulation completes.

    The behavior fields are persisted so experiment outputs can support
    validation and research-question analysis by agent traits, not only by
    aggregate movement outcomes.
    """

    agent_id: int
    origin_node: int
    departure_tick: int
    arrival_tick: int | None
    status: PacketStatus
    route_length_m: float
    travel_time_sec: float | None
    exposure_ticks: int
    num_vehicles: int = 1
    departure_delay: int = 0
    effective_departure_tick: int | None = None
    compliance_rate: float = 1.0
    information_access: float = 1.0
    rerouting_willingness: float = 1.0
    vehicle_type: Literal["car", "truck", "bus", "emergency"] = "car"
    risk_tolerance: float = 0.5
    max_flood_depth_crossable: float = 0.3
    evacuation_order_adherence: float = 1.0
    # Routing/local-knowledge result fields by Michael
    local_knowledge: float = 0.3
    known_exit_count: int = 0
    initial_target_exit_node: int | None = None
    target_exit_node: int | None = None
    actual_exit_node: int | None = None
    reroute_count: int = 0
    last_reroute_reason: str = ""
    lookahead_edges: int = 0
    route_discovery_mode: str = "fallback_full_graph"
    route_discovery_delay_ticks: int = 0
    route_search_ticks: int = 0
    route_failure_count: int = 0
    # End of routing/local-knowledge result fields by Michael
    panic_level: float = 0.2
    household_size: int = 1

    def __post_init__(self) -> None:
        if self.effective_departure_tick is None:
            self.effective_departure_tick = self.departure_tick + self.departure_delay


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
    
    # NEW FIELDS FOR RQ3
    gridlock_onset_tick: int | None = None  # First tick with >30% queue ratio
    max_queue_ratio: float = 0.0            # Peak congestion level
    
    per_agent: list["AgentResult"] = field(default_factory=list)
# #Written by Alexander 

class AgentStatus(Enum):
    """Lifecycle state of an agent (evacuee or ambulance)

    For regular agents:
    - WAITING     -> AT_NODE: departure_tick has been reached; agent placed at origin node
    - AT_NODE     -> IN_TRANSIT: agent begins traversing an outgoing edge
    - IN_TRANSIT  -> IN_QUEUE: destination edge is at capacity; agent queues at edge exit
    - IN_TRANSIT  -> EVACUATED: agent reaches an exit node while traversing
    - IN_QUEUE    -> IN_TRANSIT: queue clears; agent resumes movement
    - IN_QUEUE    -> EVACUATED: exit node is reachable from queue position
    - any non-terminal -> TRAPPED: no feasible path to any exit node exists

    For ambulances:
    - IDLE        -> MOVING: ambulance begins moving toward a trapped agent
    - MOVING      -> EVACUATING: ambulance reaches trapped agent and begins evacuation
    - EVACUATING  -> MOVING: evacuation complete, ambulance returns to idle
    - any status  -> TRAPPED: ambulance gets trapped (rare, p=0.15)

    Terminal states: EVACUATED (regular agent), TRAPPED
    """

    WAITING = auto()
    AT_NODE = auto()
    IN_TRANSIT = auto()
    IN_QUEUE = auto()
    EVACUATED = auto()
    TRAPPED = auto()



# Written by Alexander 

class AmbulanceStatus(Enum):
    """Lifecycle state of an ambulance

    - IDLE: waiting at a node, ready to respond
    - MOVING: traveling toward a trapped agent
    - EVACUATING: evacuating a trapped agent to safety
    - TRAPPED: ambulance itself is trapped (rare, p=0.15)
    """

    IDLE = auto()
    MOVING = auto()
    EVACUATING = auto()
    TRAPPED = auto()



# Written by Alexander

@dataclass
class Ambulance:
    """An ambulance that evacuates trapped agents

    The ambulance is a special agent that can be dispatched to rescue
    agents marked as TRAPPED. It moves through the network like a regular
    vehicle but has special behavior for picking up and evacuating trapped agents.

    Fields:
        ambulance_id: Unique identifier
        node_id: Current position (None until deployed)
        status: Current lifecycle state (IDLE, MOVING, EVACUATING, TRAPPED)
        target_agent_id: ID of the trapped agent being evacuated (None if idle)
        evacuation_progress: Progress toward completing evacuation (0.0 to 1.0)
        route: Current route as list of node IDs
    """

    ambulance_id: int
    node_id: int | None = None
    status: AmbulanceStatus = AmbulanceStatus.IDLE
    target_agent_id: int | None = None
    evacuation_progress: float = 0.0
    route: list[int] = field(default_factory=list)
    # Movement bookkeeping: index of node_id within route, and ticks left on
    # the current edge. Used to advance the ambulance one edge at a time.
    route_index: int = 0
    transit_remaining: float = 0.0
