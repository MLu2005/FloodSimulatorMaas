"""
Pydantic v2 configuration models for the flood evacuation simulation engine

All models use extra="forbid" to reject unknown keys, ensuring YAML files do not
silently pass with typos or deprecated fields. This module is the single source
of truth for configuration data contracts

TODO (for later): cross-validation of scenario node IDs against the canonical
network graph is performed in the simulation factory, not here
"""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScenarioConfigError(Exception):
    """Raised when a scenario YAML file fails Pydantic validation or cannot be parsed"""


class ImpactType(str, Enum):
    """Flood impact type applied to an edge

    Inherits from str to allow direct YAML string coercion via Pydantic:
    the string "closed" is automatically converted to ImpactType.CLOSED
    """

    CLOSED = "closed"
    SPEED_REDUCTION = "speed_reduction"
    CAPACITY_REDUCTION = "capacity_reduction"
    FLOOD = "flood"
    RECOVERY = "recovery"  # water recedes: reopen the edge (speed/capacity back to 1.0, depth 0)


class NetworkConfig(BaseModel):
    """Paths and topology settings for the road network

    edges_path and nodes_path are stored as str here and resolved to absolute
    Path objects by ScenarioLoader before returning to callers. exit_node_ids
    are not validated against the canonical network here - that cross-validation
    happens in the simulation factory
    """

    model_config = ConfigDict(extra="forbid")

    edges_path: str = Field(description="Relative or absolute path to the edges parquet file")
    nodes_path: str = Field(description="Relative or absolute path to the nodes parquet file")
    exit_node_ids: list[int] = Field(description="Node IDs that represent evacuation exits")


class DemandEntry(BaseModel):
    """A single demand entry specifying a vehicle group's departure."""

    model_config = ConfigDict(extra="forbid")

    origin_node_id: int = Field(description="Node ID where the vehicle group starts")
    num_vehicles: int = Field(ge=1, description="Number of vehicles in this group (minimum 1)")
    departure_tick: int = Field(ge=0, description="Simulation tick at which this group departs (minimum 0)")


class WeightedOrigin(BaseModel):
    """A weighted candidate origin node for generated demand."""

    model_config = ConfigDict(extra="forbid")

    node_id: int = Field(description="Road-network node ID used as a generated origin")
    weight: float = Field(gt=0.0, description="Relative sampling weight for this origin")


class GeneratedDemandConfig(BaseModel):
    """Compact generated-demand specification.

    This allows large individual-agent scenarios without thousands of YAML
    entries. The DemandLayer expands generated demand into regular DemandEntry
    objects before creating agents, so the rest of the simulator stays unchanged.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, description="Optional label for this generated demand group")
    mode: Literal["weighted_nodes", "spatial_random"] = Field(
        description="Origin sampling mode for generated agents",
    )
    num_agents: int = Field(ge=1, description="Number of individual agents to generate")
    num_vehicles_per_agent: int = Field(
        default=1,
        ge=1,
        description="Vehicle count represented by each generated agent",
    )
    departure_tick: int = Field(
        default=0,
        ge=0,
        description="Base departure tick assigned to generated agents",
    )
    origins: list[WeightedOrigin] = Field(
        default_factory=list,
        description="Weighted origin nodes used when mode='weighted_nodes'",
    )
    candidate_nodes: Literal["all_non_exit_nodes"] | list[int] = Field(
        default="all_non_exit_nodes",
        description="Candidate nodes used when mode='spatial_random'",
    )

    @model_validator(mode="after")
    def _validate_mode_fields(self) -> "GeneratedDemandConfig":
        if self.mode == "weighted_nodes" and not self.origins:
            raise ValueError("weighted_nodes generated demand requires at least one origin")
        if self.mode == "spatial_random" and isinstance(self.candidate_nodes, list) and not self.candidate_nodes:
            raise ValueError("spatial_random candidate_nodes list must not be empty")
        return self


class DemandConfig(BaseModel):
    """Demand configuration: a list of vehicle group entries."""

    model_config = ConfigDict(extra="forbid")

    entries: list[DemandEntry] = Field(
        default_factory=list,
        description="Explicit vehicle group demand entries",
    )
    generated: list[GeneratedDemandConfig] = Field(
        default_factory=list,
        description="Generated individual-agent demand groups",
    )

    @model_validator(mode="before")
    @classmethod
    def _coerce_single_generated_block(cls, data):
        if isinstance(data, dict) and isinstance(data.get("generated"), dict):
            data = dict(data)
            data["generated"] = [data["generated"]]
        return data


class FloodEvent(BaseModel):
    """A single flood event that impairs an edge at a given tick

    factor semantics depend on impact type:
    - CLOSED: factor is ignored (edge is fully blocked)
    - SPEED_REDUCTION: factor is the multiplier applied to baseline free-flow speed
    - CAPACITY_REDUCTION: factor is the multiplier applied to baseline edge capacity
    - FLOOD: depth_m sets water depth; speed is derived from depth at runtime
      (factor is ignored)
    """

    model_config = ConfigDict(extra="forbid")

    edge_id: int = Field(description="ID of the impaired edge")
    tick: int = Field(ge=0, description="Simulation tick at which the flood event begins")
    impact: ImpactType = Field(description="Type of impact on the edge")
    factor: float = Field(
        ge=0.0,
        le=1.0,
        description="Multiplier in [0.0, 1.0]; ignored for CLOSED and FLOOD impact types",
    )
    depth_m: float = Field(
        default=0.0,
        ge=0.0,
        description="Flood water depth in meters; used by FLOOD impact type",
    )


class StochasticHazardConfig(BaseModel):
    """Parameters for stochastic flood event generation

    When present in HazardConfig, flood events are generated stochastically
    from geographic susceptibility data rather than using the explicit events list
    """

    model_config = ConfigDict(extra="forbid")

    severity_level: float = Field(
        ge=0.0,
        le=1.0,
        description="Fraction of edges affected by flood disruption",
    )
    susceptibility_source: str = Field(
        default="data/layers/water.parquet",
        description="Path to geographic susceptibility data",
    )
    flood_type: Literal["elevation_only", "river_adjacent"] = Field(
        default="elevation_only",
        description="Strategy for flood event generation: 'elevation_only' uses terrain elevation; 'river_adjacent' starts near water bodies and propagates outward",
    )
    river_adjacent_distance: float = Field(
        default=50.0,
        gt=0.0,
        description="Maximum distance in meters from water bodies to consider edges as river-adjacent (used with flood_type='river_adjacent')",
    )
    num_seeds: int = Field(
        default=5,
        ge=1,
        description="Number of stochastic realizations to generate",
    )
    max_events: int | None = Field(
        default=None,
        ge=1,
        description="Optional cap on generated stochastic events for debug or bounded stress runs",
    )


class HazardConfig(BaseModel):
    """Optional hazard (flood) configuration

    If absent from YAML, defaults to no flood events. Callers may always
    iterate .events without a None check. If stochastic is set, flood events
    are generated stochastically instead of using the events list
    """

    model_config = ConfigDict(extra="forbid")

    events: list[FloodEvent] = Field(
        default_factory=list,
        description="List of flood events applied during the simulation",
    )
    stochastic: StochasticHazardConfig | None = Field(
        default=None,
        description="If present, flood events are generated stochastically instead of using the events list",
    )


class RoutingConfig(BaseModel):
    """Routing strategy configuration

    reroute_interval is only used by AdaptiveRouter; StaticRouter ignores it.
    congestion_weight is only used by CongestionAwareRouter
    """

    model_config = ConfigDict(extra="forbid")

    strategy: Literal["static", "adaptive", "congestion_aware", "suboptimal"] = Field(
        default="static",
        description="Routing strategy: 'static' pre-computes routes once; 'adaptive' recomputes periodically; 'congestion_aware' factors in live congestion; 'suboptimal' uses K-shortest paths with behavioral bias",
    )
    reroute_interval: int = Field(
        default=10,
        gt=0,
        description="Ticks between route recomputation (AdaptiveRouter only)",
    )
    
    # Written by Alexander
    k_paths: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Number of candidate paths for suboptimal routing strategy (K-Shortest Paths)",
    )
    
    congestion_weight: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Weight for congestion component in congestion-aware routing",
    )


class SimulationConfig(BaseModel):
    """Simulation timing configuration.

    tick_duration_sec=5.0 is chosen because the Maastricht median edge is ~65m
    at ~34 km/h, giving ~7s traversal time; 5s provides sub-traversal resolution
    without excessive tick count
    """

    model_config = ConfigDict(extra="forbid")

    tick_duration_sec: float = Field(
        default=5.0,
        gt=0,
        description="Real-world seconds per simulation tick (must be strictly positive)",
    )
    max_ticks: int = Field(
        default=3600,
        gt=0,
        description="Maximum number of ticks before the simulation halts",
    )


class OutputConfig(BaseModel):
    """Run-output controls for heavy optional artifacts."""

    model_config = ConfigDict(extra="forbid")

    write_godot: bool = Field(
        default=True,
        description="Write Godot network and per-frame agent-position JSON outputs",
    )
    godot_frame_interval: int = Field(
        default=1,
        ge=1,
        description="Record one Godot visualization frame every N simulation ticks",
    )


class BehaviorConfig(BaseModel):
    """Heterogeneous agent behavioral parameters

    Controls compliance, departure timing, information access, and rerouting
    behavior for agents. In homogeneous mode all agents share these values.
    In heterogeneous mode, DemandLayer assigns stochastic properties using
    these as distribution parameters
    """

    model_config = ConfigDict(extra="forbid")

    mode: Literal["homogeneous", "heterogeneous"] = "homogeneous"
    compliance_rate: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Fraction of agents following official routing instructions",
    )
    departure_delay_distribution: Literal["none", "uniform", "normal"] = Field(
        default="none",
        description="Distribution for agent departure delays",
    )
    departure_delay_max_ticks: int = Field(
        default=0,
        ge=0,
        description="Maximum departure delay in ticks",
    )
    information_access: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Fraction of agents with full road-status information",
    )
    information_lag_ticks: int = Field(
        default=0,
        ge=0,
        description="Ticks of staleness in an agent's road-status info; agents route on a network snapshot this many ticks old (0 = live)",
    )
    rerouting_willingness: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Probability that an agent accepts a reroute suggestion",
    )
    
    # Written by Alexander
    vehicle_type_distribution: dict[str, float] = Field(
        default_factory=lambda: {"car": 0.85, "truck": 0.05, "bus": 0.05, "emergency": 0.05},
        description="Population fractions for each vehicle type",
    )
    
    risk_tolerance_baseline: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Baseline risk tolerance for agents [0.0-1.0]",
    )
    
    max_flood_depth_crossable_baseline: float = Field(
        default=0.3,
        ge=0.0,
        le=1.5,
        description="Baseline maximum flood depth crossable in meters [0.0-1.5]",
    )
    
    evacuation_order_adherence_baseline: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Baseline compliance with mandatory evacuation orders [0.0-1.0]",
    )

    # Routing/local-knowledge behavior fields by Michael
    local_knowledge_baseline: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Baseline knowledge of alternative routes [0.0-1.0]",
    )

    known_exit_count_baseline: int = Field(
        default=0,
        ge=0,
        description="Number of evacuation exits known by each agent; 0 means all configured exits",
    )

    lookahead_edges_baseline: int = Field(
        default=0,
        ge=0,
        description="Number of planned route edges an agent can inspect for blockages; 0 means the full remaining route",
    )

    route_discovery_mode: Literal[
        "fallback_full_graph",
        "delayed_global",
        "known_only",
    ] = Field(
        default="fallback_full_graph",
        description="How agents behave when no route exists in their known local graph",
    )

    route_discovery_delay_ticks_baseline: int = Field(
        default=0,
        ge=0,
        description="Ticks spent searching before delayed_global agents use full-graph route discovery",
    )
    # End of routing/local-knowledge behavior fields by Michael
    
    panic_level_baseline: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        description="Baseline panic level [0.0-1.0] (modified by household composition)",
    )
    
    household_size_distribution: dict[int, float] = Field(
        default_factory=lambda: {1: 0.30, 2: 0.35, 3: 0.15, 4: 0.12, 5: 0.05, 6: 0.03},
        description="Population fractions for each household size (1-10)",
    )
    
    panic_modifier_solo: float = Field(
        default=-0.1,
        ge=-0.5,
        le=0.5,
        description="Panic level adjustment for solo evacuees (negative = less panic)",
    )
    
    panic_modifier_family_with_children: float = Field(
        default=0.3,
        ge=-0.5,
        le=0.5,
        description="Panic level adjustment for families with children (positive = more panic)",
    )
    
    panic_modifier_elderly_couple: float = Field(
        default=0.1,
        ge=-0.5,
        le=0.5,
        description="Panic level adjustment for elderly couples (positive = more panic)",
    )
    
    
    family_with_children_threshold: int = Field(
        default=3,
        ge=2,
        le=10,
        description="Minimum household size to be considered a family with children for panic modifier",
    )
    
    elderly_couple_threshold: int = Field(
        default=2,
        ge=2,
        le=10,
        description="Household size that could be an elderly couple for panic modifier",
    )
# End of Written by Alexander

class CapacityAddition(BaseModel):
    """A structural capacity boost applied to a specific edge

    Used for pre-disaster interventions to increase throughput on key corridors
    """

    model_config = ConfigDict(extra="forbid")

    edge_id: int
    capacity_factor: float = Field(
        gt=0.0,
        description="Multiply edge capacity by this factor",
    )


class EmergencyLink(BaseModel):
    """A temporary emergency link added to the network

    Represents pre-disaster infrastructure additions such as contraflow
    preparations or temporary road connections
    """

    model_config = ConfigDict(extra="forbid")

    from_node: int
    to_node: int
    capacity_veh_per_hour: int = Field(gt=0)
    speed_kph: float = Field(gt=0)
    length_m: float = Field(
        default=100.0,
        gt=0,
        description="Physical length of the link in metres; drives free-flow time so the link is not a 1 m teleport",
    )
    lanes_est: float = Field(default=1.0, gt=0)


class InterventionConfig(BaseModel):
    """Municipal intervention specifications applied to the network

    Structural interventions (capacity_additions, emergency_links) are applied
    before the simulation begins. Operational interventions (contraflow_edges,
    closures) are applied post-disaster during the simulation run
    """

    model_config = ConfigDict(extra="forbid")

    capacity_additions: list[CapacityAddition] = Field(default_factory=list)
    emergency_links: list[EmergencyLink] = Field(default_factory=list)
    contraflow_edges: list[int] = Field(
        default_factory=list,
        description="Edge IDs to reverse direction",
    )
    contraflow_capacity_factor: float = Field(
        default=2.0,
        gt=1.0,
        description="Factor for outbound capacity and storage when contraflow opens the opposing lanes",
    )
    closures: list[int] = Field(
        default_factory=list,
        description="Edge IDs to selectively close",
    )


# Written by Alexander 
class AmbulanceConfig(BaseModel):
    """Ambulance deployment configuration

    Defines how ambulances are deployed in the simulation to rescue trapped agents.
    Each ambulance starts at a specified node and responds to trapped agents.

    Fields:
        num_ambulances: Number of ambulances to deploy
        initial_node_ids: List of node IDs where ambulances are initially positioned
        evacuation_ticks: Number of ticks required to evacuate one agent (default 10)
        trap_probability: Probability that an ambulance gets trapped (default 0.15)
    """

    model_config = ConfigDict(extra="forbid")

    num_ambulances: int = Field(
        default=1,
        ge=0,
        description="Number of ambulances to deploy (minimum 0)",
    )
    initial_node_ids: list[int] = Field(
        default_factory=list,
        description="Node IDs where ambulances are initially positioned",
    )
    evacuation_ticks: int = Field(
        default=10,
        gt=0,
        description="Number of ticks required to evacuate one trapped agent",
    )
    trap_probability: float = Field(
        default=0.15,
        ge=0.0,
        le=1.0,
        description="Probability that an ambulance gets trapped while responding",
    )
    flood_speed_multiplier: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Speed multiplier for ambulances on flooded roads (default 0.3)",
    )
# End of Written by Alexander

class ScenarioConfig(BaseModel):
    """Root configuration object loaded by ScenarioLoader

    version field enables future YAML migration. Optional sections (hazard,
    routing, simulation, behavior, interventions) are always present on the
    object (never None) — callers do not need None checks
    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=1, description="YAML schema version for future migration")
    network: NetworkConfig
    demand: DemandConfig
    hazard: HazardConfig = Field(default_factory=HazardConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    seed: int = Field(default=42, description="Random seed for reproducible simulations")
    behavior: BehaviorConfig = Field(default_factory=BehaviorConfig)
    interventions: InterventionConfig = Field(default_factory=InterventionConfig)
    intervention_schedule: dict[int, InterventionConfig] = Field(
        default_factory=dict,
        description="Operational interventions triggered at specific ticks",
    )
    
    # Written by Alexander
    ambulance: "AmbulanceConfig" = Field(
        default_factory=lambda: AmbulanceConfig(),
        description="Ambulance deployment configuration",
    )
