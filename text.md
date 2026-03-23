1. Reframe the project correctly

This is not “build an evacuation model.” It is “build a reusable simulation engine for evacuation research.” The distinction matters.

A one-off evacuation model is optimized around one assumption set, one scenario, one graph representation, one routing method, and one output style. Your project is explicitly not that. You need to compare routing strategies, compare intervention strategies, run many what-if scenarios, vary flood severity and spatial failure patterns, support future behavioral extensions, and preserve repeatability. Chen frames evacuation work as a pipeline spanning map creation, demand generation, vehicle behavior, bottleneck identification, policy improvement, and results analysis, not as one undifferentiated block. Shahabi and Wilson treat routing under network change as a modular dynamic-routing problem. Yang separates flood, GIS/network, and behavior modules. Lin explicitly structures flood-congestion analysis into layered modules. That combination is the signature of an engine project, not a single model.

The split into Phase A, Phase B, and only later Phase C is also the right decision. Evacuee simulation and city-intervention simulation are different scientific objects. Phase A is a demand-side model: what evacuees do under disruption, congestion, and route updates. Phase B is a supply/control-side model: how the network should be reconfigured or managed. The literature separates these concerns for good reason. Shahabi and Wilson focus on scalable dynamic rerouting under changing networks; Shekhar & Kim focus on network reconfiguration heuristics such as contraflow under capacity constraints and overload; Yang couples behavior to flood and infrastructure status; Kolen shows that warning, uncertainty, evacuation timing, and self-reliance complicate any attempt to assume a single centrally controlled process. If you integrate controller logic and evacuee behavior too early, you hard-wire assumptions that should remain experimental variables.

My decisive reframing is this:

Build one codebase with one shared core and two initial execution modes. Do not build one giant “integrated simulator” first.

2. Problem decomposition

The project should be decomposed into these technical subsystems:

Data ingestion. Raw OSM road network, Maastricht study boundary, hazard layers, population/demand layers, intervention scenario inputs, calibration metadata.

Road-network preprocessing. Cleaning, simplification, attribute imputation, exit definition, origin-node assignment, stable IDs, canonical export.

Graph representation. A canonical simulation graph plus a separate geometry/render layer.

Hazard representation. Static flood footprints, time-varying flood snapshots, and later dynamic propagation models.

Evacuee model. Demand packets or grouped evacuee agents with origin, size, status, route plan, current location, and knowledge state.

Routing policies. Static shortest path, adaptive rerouting, congestion-aware routing, later forecast-aware or compliance-aware routing.

Intervention policies. Contraflow, closure, access control, capacity changes, emergency-only links, official route plans, temporary link activation.

Congestion and movement logic. Edge service capacity, storage capacity, queues, travel progress, entry blocking, rerouting triggers, trap detection.

Simulation engine. Time advancement, event scheduling, state updates, policy calls, metric collection, snapshot emission.

Scenario configuration. Versioned, validated configs for network, demand, flood, routing, interventions, seeds, outputs.

Experiment framework. Multi-scenario sweeps, seed control, results persistence, comparison, sensitivity analysis.

Metrics. Clearance time, reachability, trapped demand, throughput, queueing delay, bottleneck criticality, intervention benefit, robustness.

Visualization. Map layers, edge heatmaps, sampled-agent animation, intervention overlays, corridor zooms, time-series dashboards.

That decomposition is the minimum needed to avoid a brittle monolith.

3. Shared foundation vs separate tracks

The correct structure is:

Shared core

canonical network model
dynamic network state overlay
hazard interface
scenario/config schema
metrics and result schema
experiment runner
visualization data contract
route-cost model interface
network-action interface

Phase A specific

demand generation
grouped-agent model
movement/queue engine
routing policies
evacuee knowledge model
trap handling
evacuation metrics

Phase B specific

controller/intervention policies
graph transformation engine
intervention candidate generation
scalable evaluation heuristics
policy scoring and robustness comparison
controller-centric metrics

The way to avoid two disconnected codebases is to make both tracks consume the same CanonicalNetwork, NetworkState, HazardModel, ScenarioDefinition, and RunResult objects. The Phase B output should already be expressible as timed NetworkActions against the same network state that Phase A uses. That is the single most important integration-preparation decision.

Shekhar & Kim explicitly describe a flexible framework in which a route planner is a pluggable external module, and Yang’s DCFE architecture uses loose coupling between flood and behavior/GIS modules while maintaining tighter operational coupling where needed. That is exactly the pattern you want here.

4. Recommended architecture

I recommend this layered architecture.

config

Purpose: validated scenario definitions, parameter sets, reproducibility manifests.
Boundary: no business logic.

data

Purpose: raw-data loaders, OSM extraction, flood raster/polygon import, demand import, serialization.
Boundary: does not simulate.

network

Purpose: canonical graph schema, preprocessing, stable IDs, topology/geometry split, dynamic edge-state overlays.
Boundary: no routing policy decisions.

hazards

Purpose: convert flood inputs into edge impacts over time.
Boundary: hazard does not know agents or controller objectives.

demand / agents

Purpose: create departure schedules, grouped evacuee packets, origins/exits, knowledge classes.
Boundary: does not mutate network directly.

routing

Purpose: path planning and rerouting from network snapshots and cost predictors.
Boundary: returns plans/costs; does not execute movement.

interventions

Purpose: generate and apply reversible network transformations.
Boundary: controller logic does not own the movement engine.

simulation

Purpose: kernel, tick/update loop, event queue, state orchestration, execution modes.
Boundary: the only layer allowed to coordinate agents, hazards, routing, and interventions at runtime.

metrics

Purpose: run-level and time-series metrics, bottleneck summaries, comparative outputs.
Boundary: read-only observer of simulation state.

experiments

Purpose: factorial or sweep execution, seeds, parallelism, manifests, comparisons.
Boundary: no domain logic.

visualization

Purpose: render-oriented data views and maps.
Boundary: never the source of truth for simulation state.

The dependency rule should be strict: lower layers define data and interfaces; higher layers orchestrate them. Visualization and metrics consume outputs; they do not reach back into live mutable simulation objects.

5. Core design decisions and trade-offs

### 5.1 Time model

Recommendation: use a discrete-time mesoscopic kernel with a configurable tick, plus an event schedule for exogenous updates.

Use 5–10 second ticks for V1. Flood updates, departures, reroute checks, and controller actions happen on tick boundaries. That is simpler, more reproducible, and better synchronized with time-varying hazards and interventions than a pure event-driven SimPy-style system.

Alternatives: pure event-based simulation; continuous microscopic simulation.

Trade-off: pure event-based can be faster for sparse events, but it becomes awkward when thousands of edge capacities, travel costs, and route-validity checks change over time. Continuous microsimulation is more detailed but much heavier and harder to calibrate.

Why this is best: evacuation under flooding is dominated by synchronized network-state changes. Pyakurel explicitly notes that discrete time is a practical approximation for computationally heavy continuous models.

### 5.2 Simulation paradigm

Recommendation: a hybrid mesoscopic agent-flow model.

Represent evacuees as grouped packets moving through a link-based queueing system. Keep individual route plans and knowledge states at packet level, but compute congestion using service/storage limits at edge level.

Alternatives: pure microscopic agent-based vehicle simulation; pure max-flow/min-cost flow.

Trade-off: microscopic simulation is more realistic at lane level but much harder to scale, calibrate, and keep modular. Pure flow models are scalable but weak for route recomputation and behavior comparisons.

Why this is best: it preserves behavioral experiments in Phase A and scalable controller experiments in Phase B. It also aligns with Chen’s pipeline perspective and Shahabi’s routing abstractions while avoiding the calibration burden highlighted in microsimulation-heavy work.

### 5.3 Graph backend

Recommendation: wrap NetworkX behind your own interfaces.

Use NetworkX for preprocessing and reference shortest-path logic in V1, but never let NetworkX become the entire engine’s state model. Convert the canonical network to compact NumPy/Pandas/GeoPandas structures for runtime.

Alternatives: direct NetworkX everywhere; custom graph library immediately.

Trade-off: direct NetworkX is quick today and expensive tomorrow. A custom graph library from day one is premature.

Why this is best: you keep fast iteration now and preserve the option to replace hot-path routing or state updates later without rewriting the whole codebase.

### 5.4 What the agent knows

Recommendation: V1 agents know the current observed network state with delay, not future flood progression and not future interventions.

At reroute time they can see current blocked edges and current/smoothed congestion estimates, but they do not foresee flood propagation or controller actions that have not happened yet.

Alternatives: perfect knowledge; purely local knowledge; forecast-aware knowledge.

Trade-off: perfect knowledge is too optimistic. Pure local knowledge makes routing unrealistically myopic for municipal evacuation. Delayed current-state knowledge is the best baseline.

Why this is best: Shahabi’s dynamic-routing framing assumes network changes are not known in advance and routes update after changes are detected. Kolen’s flood lessons show forecasts themselves are uncertain and operational assessments change over time.

### 5.5 Capacity model

Recommendation: each edge gets both service capacity and storage capacity.

Service capacity governs outflow rate. Storage capacity governs how many vehicle-equivalent units can occupy the edge before upstream entry is blocked.

Alternatives: only travel-time penalties; detailed turn-movement/node-signal models.

Trade-off: travel-time-only models miss queue blocking. Full turn-lane/node-signal models are too much for V1.

Why this is best: it gives you meaningful bottlenecks, approximate spillback, and intervention sensitivity without needing lane-level coding.

### 5.6 Congestion model

Recommendation: simulate congestion by queue/service logic; estimate route costs with a predicted travel-time model that combines free-flow time, current occupancy, queue delay, and hazard penalties.

Alternatives: BPR-only cost updates; purely simulated realized times without predictive routing.

Trade-off: BPR-only is easy but can miss blocking. Pure realized-time routing reacts too late.

Why this is best: it separates actual movement from route estimation, which is cleaner architecturally and closer to how real routing guidance works.

### 5.7 Flood disruption in V1

Recommendation: use spatially structured edge impacts derived from flood polygons or rasters, not random edge failure as the main disruption model.

Support three impact modes:

binary closure
speed degradation
capacity reduction

Keep thresholds configurable. A reasonable initial convention is to treat sufficiently deep water as impassable and intermediate depths as reduced-speed/reduced-capacity.

Alternatives: uniform random failure; full hydrodynamic coupling immediately.

Trade-off: random failure is easy but scientifically weak for flood studies. Full hydrodynamics is powerful but too heavy for first build.

Why this is best: Lin uses a binary exposure flag for flooded roads, and Salvo uses geoprocessed disruption scenarios with invalid or very high-cost flooded sections. That is the correct V1 abstraction.

### 5.8 Preparing for dynamic flood propagation later

Recommendation: keep flood as a separate hazard layer that maps onto the road network, preferably through grid/raster snapshots.

Alternatives: store flood status directly as network attributes only.

Trade-off: embedding flood directly into the graph is simpler initially but harder to evolve into dynamic, spatially continuous hazard models.

Why this is best: Fan shows that flood spread and recession are spatial-temporal processes that can be modeled separately and then mapped to road-network impacts; Yang also keeps flood and network/behavior modules separate.

### 5.9 Intervention representation

Recommendation: interventions should be reversible timed overlays on top of an immutable base network.

Examples:

reverse direction
change lane/capacity multiplier
close edge
mark edge emergency-only
add temporary edge
bias route costs toward official corridors

Alternatives: mutate the base graph destructively; encode each intervention inside routing logic.

Trade-off: destructive graph editing becomes messy in experiments and impossible to compare cleanly. Routing-embedded interventions create coupling debt.

Why this is best: it supports both Phase B standalone evaluation and later integrated event-driven interaction.

### 5.10 Realism vs feasibility

Recommendation: preserve realism where it changes results materially:

real OSM topology
spatial flood structure
capacity/storage bottlenecks
dynamic rerouting
timed network changes

Postpone realism that mostly increases implementation cost:

lane-level signal phases
detailed driver psychology
multimodal pedestrian/vehicle coupling
full hydrodynamics
online optimization/RL in the live loop

That is the right scientific balance for V1.

6. Best Version 1 baseline

Phase A — Evacuee Simulation

V1 must include

real Maastricht road graph from OSM
spatially structured flood disruption
grouped vehicle-equivalent evacuee packets
multiple origins and multiple exit gates
fixed-step queue-based movement
three routing strategies: static, adaptive, congestion-aware
rerouting at nodes
trapped-demand detection
reproducible scenario sweeps
edge-centric visualization and metrics

V2 should add

dynamic flood progression
heterogeneous knowledge classes
staged warning/departure timing
partial reroute compliance
better spillback and node handling
district-level demand calibration

V3 / future

multimodal evacuation
dynamic shelter choice if needed
forecast-aware routing
empirical data assimilation
learning-based routing policies

Phase B — City Intervention Simulation

V1 must include

graph transformation actions
candidate contraflow corridors
closures and access controls
capacity changes and directional bias
official-route overlays
scalable heuristic evaluation
shared metrics and scenario schemas with Phase A

V2 should add

state-triggered policies
intervention sequencing over time
policy cost/feasibility constraints
robustness optimization across flood realizations

V3 / future

optimization and RL
sensor/data-driven controller updates
emergency-vehicle class handling
operational signal timing where truly needed

Phase C — Integrated Simulation

V1: do not build the full integrated simulator yet. Build only the interfaces that make it possible later.

V2: timed network actions emitted by controller and consumed by evacuee simulator; compliance parameter; knowledge models.

V3: fully co-adaptive city-behavior interaction, warning timing, non-compliance, policy-behavior experiments, optimization.

That is the strongest architecturally sound scope.

7. Evacuee Simulation design

Grouped agents vs individual agents

Use grouped vehicle packets, not person-level agents, in V1.

A packet should represent a cohort departing from one origin node or small zone. It carries:

units_veh
units_people
origin_node
current_location
route_plan
knowledge_state
status

This is closer to Shahabi’s grouped-evacuee abstraction than to full micro vehicles, and it is the right compromise for city-scale experiments.

Source nodes and exit nodes

Origins should come from population-weighted zones mapped to nearest feasible nodes. Exits should not be arbitrary sinks at the city boundary. They should be explicit evacuation gates located on outbound corridors beyond the urban core and beyond the main flood-threat area.

Use a super-sink internally, but only after selecting realistic exit gates.

Routing policies

Implement three V1 policies.

Static shortest path
Compute route at departure using free-flow plus flood-closure costs.

Adaptive rerouting
Recompute when route becomes invalid or when agent reaches a reroute checkpoint.

Congestion-aware routing
Use predicted edge costs from current occupancy/queue state plus hazard penalties.

These correspond directly to your Phase A research question.

Rerouting triggers

Use rerouting only at nodes, never mid-edge, triggered by:

next edge unavailable,
periodic review interval,
ETA deterioration beyond a threshold,
official route directive change in future integrated mode.

Continuous rerouting every tick is a mistake; it produces oscillation and needless compute cost.

Queueing and edge traversal

Each edge should maintain:

moving packets in transit,
an exit-ready queue,
current occupancy,
remaining storage,
service rate.

Packets entering an edge receive a free-flow traversal time. Once they reach the edge end, they join an exit queue if downstream discharge is constrained.

Trapped agents

Distinguish:

temporarily stranded: waiting, but a future path may appear;
permanently trapped: no feasible path to any exit under current reachable network and future-horizon assumptions.

Do not collapse those into one metric.

Travel-time updates

Maintain both:

realized travel time from simulation state,
predicted travel time used by routing.

Predicted times should be smoothed to avoid oscillation. Use an EWMA or capped queue-delay estimate.

What does an evacuee know?

The best V1 baseline is:

Agents know the current state of the open network and current congestion estimates with a short information delay, but they do not know future flood progression or future controller actions.

Later alternatives:

perfect-information evacuees
local-only evacuees
forecast-aware evacuees
heterogeneous knowledge classes
official-guidance-following evacuees

This is where Kolen’s uncertainty and self-reliance lessons matter. Warning and threat perception belong in later model expansions, but the baseline should not pretend perfect foresight.

8. City Intervention Simulation design

The city should be modeled as a network-level controller, not as another agent population.

Intervention abstractions

Represent interventions as typed actions.

Contraflow

reverse eligible directional edges or redistribute directional lane capacity on paired corridors

Selective closures

close edges to general evacuees to prevent conflict or keep areas clear

Emergency-only routes

mark edges accessible only to emergency class or controller-privileged demand

Temporary added links

activate pre-specified temporary bypasses, shoulder-running links, bridge substitutes, or emergency connectors

Increased capacity

shoulder use, lane addition, turning-capacity simplification, outbound bias

Directional prioritization

edge cost reduction or service boost for outward movements along preferred corridors

Official routing plans

route advisories represented as edge biases or mandatory corridor assignments

What kind of simulator should Phase B be?

Recommendation: Phase B should be a hybrid of graph-transformation-based and policy-based simulation, evaluated with an aggregate/mesoscopic flow oracle.

Not pure flow-based, because interventions are network transformations.
Not pure graph-transformation-only, because you need demand-sensitive evaluation.
Not pure detailed agent-based, because controller search will become too slow.

The clean design is:

controller proposes NetworkActions,
those actions produce a modified NetworkState,
a fast evaluator estimates evacuation performance,
the best candidates can optionally be re-evaluated in the slower Phase A engine.

That matches the literature: Shekhar & Kim use scalable heuristics tied to route-planner outputs and overload regimes; Chen treats policy improvement as part of a broader simulation pipeline; Salvo uses what-if disruption scenarios and adaptive management.

9. Integration pathway

The integration path should be designed now, but implemented later.

The interfaces that must exist from the start are:

HazardSnapshot(t) → edge impacts
NetworkActionBatch(t) → controller actions
KnowledgeSnapshot(t, agent_class) → what evacuees can perceive
RouteDirective → official route recommendation or constraint
NetworkState.apply(...) → single application point for hazard and intervention changes

In the integrated version, the propagation flow should be:

flood model updates hazard state,
controller policy observes aggregated state and emits network actions,
network state is updated,
agents receive filtered knowledge of those changes,
routing policies reroute where triggered,
movement engine advances packets.

Compliance and non-compliance should not be hacked in as special cases. They should be handled by a separate guidance-response layer:

intervention emits official corridor bias,
agent applies it according to compliance parameter and knowledge class.

That lets you run routing-vs-intervention interaction experiments cleanly later.

10. Road network and data model

Building Maastricht from OpenStreetMap

Use OSMnx for ingestion, but not as the permanent runtime model.

Extraction strategy

define Maastricht study polygon,
expand it outward to include outbound evacuation corridors and realistic exit gates,
extract drivable network,
project to metric CRS,
simplify topology while preserving geometry,
export to canonical graph tables.

Do not clip too tightly to municipal limits. Evacuation exits are a regional concept, not an administrative one.

Graph cleaning and simplification

Preserve:

oneway structure
bridges/tunnels
road class
geometry
raw OSM lineage IDs

Remove or flag by config:

inaccessible private roads
non-vehicular edges
irrelevant service links unless they matter operationally

Preserve geometry

The simulation edge should keep its full polyline geometry even if the runtime movement model only tracks edge_id + progress. That is essential for later visualization and hazard overlay.

Node and edge attributes

Minimum node fields:

node_id, x, y, geom, type, exit_flag

Minimum edge fields:

edge_id, u, v, geom, length_m, road_class, lanes, maxspeed, oneway, bridge, tunnel, osm_ids, ff_time_s, service_capacity_vps, storage_capacity_veh

Capacity estimation

Capacity should be estimated from lanes and class heuristics, with imputation when OSM tags are missing. The imputation table must be explicit and versioned, not buried in code.

Exit definition

Define exits as selected outbound corridors on the buffered network, then connect them to a super-sink for routing purposes. That is much better than treating every boundary crossing as equally valid.

Origin demand assignment

Assign population demand from neighborhoods or grid cells to nearby feasible origin nodes. Use grouped packets, not one agent per person. Keep a separate mapping table from demand zone to network origin for reproducibility.

Reproducibility of preprocessing

Every preprocessing run should persist:

OSM query parameters
boundary polygon
simplification settings
imputation rules
exit-selection rules
software version
resulting canonical network hash

This is not optional.

11. Flood disruption model

Recommended V1

The best V1 hazard model is:

an exogenous, spatially structured flood-impact layer that maps flood depth or flood status onto edges at one or more times and converts that into edge-state changes.

Use tiered impacts, for example:

open
degraded speed
degraded capacity
closed
emergency-only

The exact thresholds should be config values, not hard-coded truths.

Why not uniform random failure?

Random failure is acceptable as a synthetic stress test, but it is not the main flood model. Floods are spatially clustered and topology-sensitive; your main model must reflect that.

Binary removal vs partial degradation

Support both from day one. Binary closure is simple and scientifically interpretable. But partial degradation is necessary because many roads become bad before they become impossible.

Lin’s framework explicitly uses a flood-depth exposure flag to mark impassable roads, while Salvo’s disruption scenarios remove or heavily penalize flooded sections. That is the right V1 baseline.

Path to dynamic flood modeling

Later, replace the exogenous snapshots with a HazardModel that can be backed by:

raster time series from a hydraulic model,
simplified propagation models,
Fan-style contagion/percolation models over road-space or grid-space.

Fan’s work is especially important architecturally: flood propagation and recession should be modeled as a dynamic spatial process in its own layer, then translated into road impacts, not conflated with routing logic.

12. Congestion and movement model

A feasible but meaningful V1 movement model should be link-based and queue-based.

Queueing

Use FIFO edge queues for general traffic. Each edge has an outflow service limit per tick. When downstream entry is blocked or service is exhausted, packets wait.

Bottlenecks

A bottleneck exists when service demand persistently exceeds service capacity or downstream storage availability. Persist those bottlenecks in metrics and visualization.

Edge occupancy

Track both in-transit load and queued load. That distinction matters because an edge can be physically full even if few packets are near the exit.

Travel-time updates

Actual travel time is realized from movement. Routing uses a predicted cost:
predicted = free_flow + expected_queue_delay + hazard_penalty + optional directive_bias

Congestion-aware weights

Predicted queue delay should be based on current queue length and discharge rate, smoothed over time. Routing should not use raw instantaneous spikes.

Spillback

Recommendation: include approximate spillback in V1 through storage capacity and upstream entry blocking, but postpone full node-level spillback and turn-lane competition.

That is the right realism boundary. You need some blocking physics; you do not need a full signalized junction model yet.

Aggregate vs individual movement

Actual runtime entities are grouped packets. Metrics are aggregated. Visualization may sample or interpolate packets for display, but the engine does not simulate every car separately.

13. Visualization architecture

This section is critical, and the right answer is not “subdivide the graph until animation looks better.”

Separate simulation from visualization

Use three representations:

Simulation representation
Topological graph plus dynamic state arrays.

Geometry representation
Polyline and point geometries for map rendering.

Visualization state representation
Time-indexed render records, such as edge load, queue length, speed, closure state, intervention flags, and optional sampled packet positions.

The simulation should only need edge_id + progress. The visualization layer can convert that into geographic position by interpolating along the edge’s polyline geometry.

Continuous edge-progress visualization

For sampled agents or packets, render position by:

take the edge geometry,
compute cumulative segment lengths,
interpolate point at progress ratio.

No extra simulation nodes are required for this.

When to show individual agents

Show individual agents only when:

the scenario is small,
the run is thinned/sampled,
or the view is a zoomed corridor/subgraph.

When to show edge densities

For full-city dense runs, the default should be:

edge occupancy heatmap,
queue-length heatmap,
speed heatmap,
exit throughput plot,
blocked/intervened edge overlays.

This is vastly more informative than thousands of unreadable dots.

How to show blocked roads

Blocked roads should be a strong overlay layer:

distinct color
thick stroke
optionally hatch or opacity change

How to show interventions

Use direction arrows, changed edge styling, or access-class symbols for:

contraflow
closures
emergency-only status
temporary links
official route corridors

Heatmaps, layered maps, zoomed subgraphs, animations

Baseline visualization

static map snapshots at key times
edge heatmaps
cumulative evac/throughput curves
one corridor zoom
one intervention overlay

Better demo/presentation visualization

synchronized animation with
full-city edge heatmap
zoomed bottleneck inset
sampled agent traces
intervention arrows
metrics panel

When graph refinement is justified

Only refine/split edges if there is a modeling reason:

long edge spans materially different flood zones,
long bridge/tunnel needs separate hazard status,
storage/travel-time granularity is too coarse,
intersection behavior needs more resolution.

Do not refine the graph solely to make dots move more nicely.

What should be explicitly avoided

Avoid:

full-city animation of every agent as a dot
subdivision of all edges only for rendering
3D or cinematic visualization before the model is stable
treating visualization geometry as simulation truth

That last mistake causes long-term architecture damage.

14. Codebase structure

A concrete Python structure could look like this:

project/
pyproject.toml
README.md
configs/
base/
network.yaml
demand.yaml
hazard.yaml
routing.yaml
intervention.yaml
outputs.yaml
scenarios/
maastricht_baseline.yaml
maastricht_flood_s1.yaml
maastricht_flood_s2.yaml
...
experiments/
evacuee_matrix.yaml
intervention_matrix.yaml

src/
flood_evac/
config/
models.py
loader.py
data/
osm_ingest.py
boundary.py
demand_ingest.py
hazard_ingest.py
io.py
network/
canonical.py
preprocess.py
impute.py
exits.py
overlays.py
transforms.py
hazards/
base.py
static_overlay.py
time_series.py
percolation.py
mappers.py
demand/
zones.py
assignment.py
departures.py
agents/
state.py
knowledge.py
routing/
base.py
costs.py
shortest_path.py
adaptive.py
congestion_aware.py
interventions/
actions.py
base.py
heuristics.py
official_plan.py
simulation/
kernel.py
events.py
state.py
evacuee_mode.py
intervention_mode.py
integrated_mode.py
metrics/
collectors.py
summaries.py
experiments/
runner.py
matrix.py
compare.py
viz/
render_state.py
maps.py
animation.py
dashboards.py
utils/
rng.py
logging.py
timing.py

tests/
unit/
integration/
regression/
toy_networks/

notebooks/
analysis_only/
figure_generation_only/

outputs/
networks/
runs/
experiments/
figures/

Two rules matter:

notebooks are for analysis and figures only, never core logic;
outputs must be machine-readable first, presentation-friendly second.

15. Core interfaces and abstractions

These should exist from day one.

NetworkState

Purpose: runtime view of the network under current hazard and intervention overlays.

Essential fields:

base network reference
dynamic edge status
capacity multipliers
speed multipliers
access classes
queue lengths
occupancies
predicted costs

Essential methods:

apply_actions(actions, t)
apply_hazard(snapshot, t)
edge_costs(mode)
is_edge_open(edge_id, agent_class)
snapshot()

Coupling to avoid:

do not let routing or visualization mutate it directly.

HazardModel

Purpose: provide edge-impact snapshots over time.

Essential fields:

source data refs
time index
mapping rules
thresholds

Essential methods:

snapshot(t)
edge_effects(network, t)

Coupling to avoid:

hazard should not know about route choice or controller goals.

RoutingPolicy

Purpose: produce and revise route plans.

Essential fields:

policy params
cost model ref
reroute rules

Essential methods:

plan(agent, state)
should_reroute(agent, state)
replan(agent, state)

Coupling to avoid:

do not give routing policies direct write access to agent movement or network actions.

InterventionPolicy

Purpose: propose network actions.

Essential fields:

candidate corridor sets
constraints
scoring rules

Essential methods:

propose(state, demand_summary, t)
score(plan, result)
finalize(plan)

Coupling to avoid:

do not make controller logic depend on low-level packet internals.

SimulationState

Purpose: single source of truth for one run.

Essential fields:

current time
RNG state
network state
active agents/packets
pending events
metrics collector
mode-specific state

Essential methods:

advance_tick()
emit_snapshot()

Coupling to avoid:

do not let external analysis code modify live state.

AgentState

Purpose: represent evacuee packet state.

Essential fields:

id
origin
size
current edge/node
progress
route plan
status
reroute count
knowledge class

Essential methods:

minimal; keep it data-centric.

Coupling to avoid:

do not embed whole graph objects or expensive cached structures inside every agent.

ScenarioDefinition

Purpose: fully specified, reproducible run description.

Essential fields:

network dataset
hazard config
demand config
routing config
intervention config
mode
seed
output settings

Essential methods:

validation/serialization only.

Coupling to avoid:

no live objects or lambdas inside scenario configs.

MetricsCollector

Purpose: capture metrics incrementally and finalize results.

Essential fields:

per-tick counters
bottleneck trackers
completion stats
route-change stats

Essential methods:

on_tick(state)
on_event(event)
finalize()

Coupling to avoid:

collector should observe, not control.

ExperimentRunner

Purpose: run scenario matrices reproducibly.

Essential fields:

experiment manifest
parallelism settings
output root

Essential methods:

run_one(scenario)
run_many(matrix)
compare(results)

Coupling to avoid:

experiment runner should not know domain logic beyond scenario dispatch.

Visualizer

Purpose: render outputs from saved run results.

Essential fields:

geometry refs
render config
metric refs

Essential methods:

render_map(run, t)
render_animation(run)
render_dashboard(run)

Coupling to avoid:

no visualization-time access to live mutable kernel objects.

One extra interface is worth adding now even if unused initially:

KnowledgeModel

Purpose: define what changes an agent can perceive and when.

It will be essential later for warning timing, compliance, and partial information.

16. Experiment framework and reproducibility

This engine only becomes scientifically useful when experiments are systematic and repeatable.

Configuration

Use layered YAML plus Pydantic validation. Separate:

network preprocessing config
hazard config
demand config
routing config
intervention config
experiment matrix config

Seeds

Use a single master seed per run, then derive deterministic sub-seeds for:

demand generation
grouped-agent packing
stochastic hazard variants
controller randomness
sampled visualization

That avoids accidental cross-module randomness drift.

Logging

Persist:

resolved scenario config
software version / git commit
master seed and derived seeds
run timestamps
warnings and invalid assumptions
preprocessing manifest hash

Result persistence

Store:

run summary as JSON
time series as Parquet
network snapshots as GeoParquet or Feather
experiment-level comparison tables as Parquet/CSV
figures separately

Scenario comparison

Use tidy outputs so every run can be compared along dimensions like:

flood severity
damage seed
routing policy
departure profile
intervention plan
demand level
later, compliance and warning timing

Good experiment matrices

For Phase A, start with something like:

3 flood severities
3 routing policies
3 departure profiles
10–20 seeds

For Phase B:

3 flood severities
4–6 intervention policies
2 demand levels
10 seeds

For later integration:

flood severity × routing policy × intervention policy × compliance × warning timing

Salvo’s what-if scenario framing and Chen’s emphasis on scenario variation strongly support this style of experiment design.

17. Implementation roadmap

Phase 1 — Foundation/setup

Goal: establish the shared core.

Deliverables:

repo structure
scenario/config schema
canonical network schema
run manifest format
test harness with toy graphs

Dependencies:

none

Risks:

over-abstracting before anything runs

Exit criteria:

toy network runs with deterministic outputs

Phase 2 — Network ingestion and preprocessing

Goal: build the Maastricht canonical graph pipeline.

Deliverables:

OSM ingest
cleaning/simplification
capacity/speed imputation
exit selection
preprocessing manifests
saved canonical dataset

Dependencies:

Phase 1

Risks:

bad graph cleaning, unstable IDs, hidden preprocessing assumptions

Exit criteria:

canonical Maastricht dataset reproducibly regenerated from config

Phase 3 — Baseline evacuee simulation

Goal: Phase A V1.

Deliverables:

grouped-agent demand generation
discrete-time kernel
queue-based movement
static/adaptive/congestion-aware routing
core metrics

Dependencies:

Phase 2

Risks:

congestion model too weak, rerouting unstable

Exit criteria:

scenario runs with sensible clearance-time and bottleneck outputs

Phase 4 — Baseline intervention simulation

Goal: Phase B V1.

Deliverables:

network-action layer
contraflow/closure/capacity actions
controller evaluation loop
fast heuristic scoring

Dependencies:

Phases 1–3

Risks:

controller model accidentally depends on evacuee internals

Exit criteria:

intervention scenarios compare cleanly against baseline

Phase 5 — Experiment framework

Goal: reproducible sweeps.

Deliverables:

matrix runner
parallel execution
result persistence
comparison summaries

Dependencies:

Phases 3–4

Risks:

silent config drift, broken reproducibility

Exit criteria:

full experiment matrix reproduced from one manifest

Phase 6 — Visualization layer

Goal: readable, scalable outputs.

Deliverables:

edge heatmaps
blocked-road overlays
exit throughput plots
corridor zooms
optional sampled-agent animation

Dependencies:

Phases 2–5

Risks:

visualization coupled to simulation state

Exit criteria:

dense city runs are interpretable without per-agent dots

Phase 7 — Optional integration

Goal: minimal viable Phase C.

Deliverables:

timed network actions consumed by evacuee mode
knowledge/compliance scaffolding
interaction experiment matrix

Dependencies:

mature Phase A and B

Risks:

integrating before both tracks are stable

Exit criteria:

one integrated experiment runs without new data-model rewrites

Phase 8 — Final evaluation

Goal: research-grade comparative study.

Deliverables:

sensitivity analysis
robustness analysis
routing-vs-intervention comparisons
documented assumptions and limitations

Dependencies:

all previous phases

Risks:

weak experiment design or over-interpretation

Exit criteria:

publishable results with reproducible manifests

18. Risks and failure modes

Overengineering

Why it matters: you can lose months on abstractions before a single evacuation run exists.

Mitigation: thin interfaces, toy-network tests, build Phase A and B on the same core early.

Underengineering

Why it matters: direct NetworkX-and-notebooks code will collapse when you add interventions, hazard time series, or repeatable experiments.

Mitigation: canonical schemas, immutable base network, overlay-based state, config-first runs.

Integrating too early

Why it matters: controller assumptions and evacuee assumptions get entangled before either is validated.

Mitigation: Phase C only after Phase A and B stabilize.

Unrealistic congestion model

Why it matters: routing comparisons become meaningless if congestion is just a decorative penalty.

Mitigation: edge service/storage capacities, queues, blocked entry, bottleneck metrics, sensitivity analysis.

Weak hazard model

Why it matters: flood evacuation results become “road failure toy experiments.”

Mitigation: spatially structured hazard overlays from real flood layers in V1; random failure only as a stress-test side case.

Unreadable visualization

Why it matters: the team will misread results and over-trust pretty animations.

Mitigation: edge heatmaps first, sampled agents second, corridor zooms, separate geometry layer.

Poor experiment design

Why it matters: you can produce large numbers of runs with low inferential value.

Mitigation: explicit factorial matrices, seeds, baselines, confidence intervals, robustness summaries.

Routing/intervention coupling mistakes

Why it matters: controller effects become impossible to interpret if they are buried inside routing costs or vice versa.

Mitigation: typed network actions, explicit official-route directives, separate knowledge/compliance layer.

Choosing SUMO too early as the core

Why it matters: calibration, network coding, and integration overhead can dominate the project. Chen and Salvo show microsimulation is useful but costly; Shekhar also notes its practical limits at scale. Use it later as validation/export, not as the engine’s primary spine.

19. Final recommendation

The single best architecture is:

a Python mesoscopic simulation engine with

an immutable canonical Maastricht road graph,
a dynamic network-state overlay,
a separate hazard layer,
a packet-based evacuee movement engine for Phase A,
a network-action/controller engine for Phase B,
shared configs, metrics, experiments, and visualization contracts,
and only later a timed-action integration layer for Phase C.

The single best V1 scope is:

Phase A: real OSM Maastricht + spatial flood disruption + grouped evacuee packets + queue-based congestion + static/adaptive/congestion-aware routing + experiment runner + edge-centric visualization.

Phase B: the same network and hazard foundation + controller-side graph transformations + contraflow/closure/capacity policies + scalable heuristic evaluation + what-if scenario comparison.

The clearest separation between Phase A and Phase B is:

Phase A asks how demand moves on a disrupted network.
Phase B asks how the network should be changed before or during evacuation.

The clearest path to future integration is:

make Phase B output timed NetworkActions against the same NetworkState that Phase A already consumes, and introduce a separate knowledge/compliance layer when you are ready to let evacuees react to city policy.

My decisive advice is to start with this engine, not with SUMO as the core, not with a notebook stack, and not with an integrated behavior-policy simulator. Build the shared core once, build Phase A and Phase B as siblings, and let Phase C be an additive convergence step rather than a rewrite