# Visualization Strategy

## Goal

Build a custom visualization system for the flood evacuation simulator that can grow with the model instead of stopping at static charts.

The current codebase only exports:

- run summary JSON
- tick-level aggregate CSV
- one static evacuation curve plot

That is enough for reporting, but not enough for:

- spatial playback
- congestion inspection
- hazard evolution
- agent inspection
- scenario comparison

## Research Summary

### Mesa

Mesa's official visualization stack is browser-based and centers on:

- step / play / pause / reset controls
- parameter controls
- space view + charts

Useful lesson:

- keep the simulation engine separate from the viewer
- design around replay controls and metrics panels from the start

Not a direct fit:

- Mesa is generic ABM tooling, not road-network transport visualization

### MATSim + VIA / SimWrapper

MATSim's official docs emphasize event files as the visualization substrate.
Their visualization ecosystem is split into:

- raw simulation output
- post-processing
- dashboards / playback tools

Useful lessons:

- treat visualization as a first-class output pipeline, not an afterthought
- keep output file-based so runs can be explored later
- support both playback and dashboard analytics
- generate project-specific dashboards instead of one fixed GUI

This is the strongest pattern for this project.

### SUMO / sumo-gui

SUMO's official tooling supports:

- live GUI playback
- edge-related data overlays
- style / color / scaling settings
- multiple output files for positions, routes, and state

Useful lessons:

- map layers and edge overlays matter as much as moving vehicles
- the viewer must expose traffic-state layers, not just moving agents
- the data contract should support both live and offline playback

### A/B Street

A/B Street shows the most useful product-level pattern for your use case:

- detailed 2D map-based visualization
- bird's-eye view plus individual-agent follow mode
- editable network overlays
- performance-aware simulation / rendering tradeoffs

Useful lessons:

- domain-specific map visualization is far more compelling than generic charts
- follow-one-agent and inspect-a-bottleneck are both important workflows
- a transport simulation viewer should feel like a map tool, not a notebook widget

## Recommendation

Build your own visualization layer.

Do not build around notebook-only tooling.
Do not stop at Matplotlib exports.
Do not couple rendering directly into the simulation loop.

The right direction is:

1. Keep the simulation engine headless.
2. Export a richer run bundle after each simulation.
3. Build a browser-based custom viewer for replay and analysis.

## Why Custom Is The Right Choice Here

This project already has transport-specific concepts that generic ABM visualizers do not understand:

- road edges with geometry
- queue counts and edge occupancy
- flood hazards and closures
- routing strategy changes
- interventions such as closures and contraflow
- evacuation exits and trapped agents

A custom viewer can represent these directly as:

- road heatmaps
- queue overlays
- hazard layers
- route traces
- evacuation progress panels
- scenario diff views

That will scale better than trying to force the project into a generic ABM visualization framework.

## Proposed Architecture

### 1. Output Contract First

Define a visualization run bundle per simulation:

- `manifest.json`
- `network_nodes.parquet`
- `network_edges.parquet`
- `tick_metrics.parquet`
- `edge_state.parquet`
- `agent_state.parquet` or sampled agent traces
- `hazard_events.parquet`
- `interventions.parquet`

The viewer should read files produced by the simulator, not call simulator internals directly.

### 2. Two Visualization Modes

Support two levels from the start:

- aggregate mode
  - edge congestion
  - queue heatmap
  - closures / hazards
  - evacuation totals over time
- agent mode
  - animate packets / agents
  - inspect one agent's route, state, and delays

Aggregate mode should be the default because it will scale better.

### 3. Browser-Based Map Viewer

Recommended stack:

- frontend: TypeScript + React
- map rendering: MapLibre GL JS
- high-volume overlays: deck.gl
- charts: ECharts or Plotly

Why:

- geospatial road networks are the center of the product
- deck.gl is strong for large moving or time-filtered layers
- MapLibre avoids vendor lock-in

### 4. Minimal Backend, Mostly File-Based

Prefer one of these:

- phase 1: no backend, load local exported files
- phase 2: lightweight Python API for browsing runs and serving chunked data

Recommended Python backend when needed:

- FastAPI

The backend should stay thin:

- list runs
- load metadata
- stream parquet / geojson slices
- optional scenario comparison endpoints

Do not put visualization logic in the backend if the frontend can handle it.

## Required Data Additions In This Codebase

Right now the engine does not export enough spatial state for a serious viewer.

You need to add, at minimum:

### Per-tick edge state

For each tick and edge:

- edge_id
- occupancy
- queue_count
- speed_multiplier
- capacity_multiplier
- closed flag

This enables:

- congestion heatmaps
- bottleneck playback
- flood impact playback

### Per-tick agent state

For each tick and agent or packet:

- agent_id
- status
- current_node_id
- current_edge_id if present
- progress_on_edge if available
- route snapshot or next hop
- num_vehicles

This enables:

- moving vehicles
- agent inspection
- route debugging

### Event stream

Keep hazard and intervention actions as explicit time-stamped records:

- tick
- event_type
- target_edge_id
- payload

This enables:

- timeline annotations
- intervention playback
- scenario explanation

## UI Design

The first useful custom viewer should have four panels:

### Map

- road network base layer
- queue heatmap
- flood / closure overlay
- exits and demand origins
- optional moving agents

### Timeline

- play / pause / step
- scrub bar
- speed control
- tick and wall-clock display

### Metrics

- evacuated / trapped / active over time
- queue totals
- bottleneck ranking
- clearance time

### Inspector

- selected edge details
- selected node details
- selected agent details
- active hazards / interventions

## Performance Strategy

Do not try to animate everything at full fidelity immediately.

Use this progression:

1. tick-level aggregate playback only
2. selected-agent playback
3. sampled-agent playback
4. full animation only if data size and browser performance remain acceptable

Storage guidance:

- Parquet for bulk tabular state
- GeoJSON only for smaller network or derived overlays
- precompute edge centroids / simplified geometries for animation layers

## Suggested Delivery Plan

### Phase 1

- define visualization export schema
- export tick metrics + per-tick edge states
- build a local replay dashboard with map + timeline + charts

### Phase 2

- export agent states
- add agent playback and inspector
- add hazard / intervention timeline markers

### Phase 3

- add scenario comparison mode
- add exportable dashboard views for reports
- add performance optimizations for large runs

## Recommended Near-Term Scope For This Month

For a one-month project, the highest-value target is:

1. custom browser viewer
2. offline replay from exported run bundles
3. edge-level congestion and hazard playback
4. evacuation progress charts
5. basic agent inspection

That is ambitious but realistic, and it produces something your group can keep extending.

## Final Direction

Best path:

- own visualization product
- browser-based
- map-first
- file-based replay
- aggregate-first, agent-second

Closest inspiration:

- MATSim / SimWrapper for output-driven dashboards
- SUMO for layered transport state visualization
- A/B Street for map-first transport storytelling
- Mesa for simple playback controls and metrics composition
