# Visualization Protocol v0

## Purpose

This protocol is the first foundation for a dedicated visualization product.

It is designed to support:

- offline replay first
- native 3D renderer first
- future live streaming
- future web dashboard reuse

The simulator remains headless.
The renderer reads a run bundle.

## Design Rules

1. The simulator must not depend on a specific renderer.
2. The protocol must describe what happened, not how to draw it.
3. Static scene data and dynamic replay data must be separated.
4. The first protocol version should match the current engine, not an imagined future engine.
5. Missing data should be explicit in the manifest.

## Coordinate Model

The current canonical network already stores projected planar coordinates on nodes:

- `x`
- `y`

For protocol v0:

- `x` maps to world `x`
- `y` maps to world `z`
- vertical world `y` is renderer-defined for now

This keeps the protocol renderer-agnostic while preserving the network geometry.

## Bundle Layout

Each run bundle is a directory containing:

```text
run_x/
  manifest.json
  run_summary.json
  network_nodes.json
  network_edges.json
  tick_metrics.json
  timeline_events.json
  edge_state_frames.json
  packet_state_frames.json
```

## File Roles

### `manifest.json`

Bundle-level metadata:

- protocol version
- scenario id
- seed
- routing policy
- tick duration
- max tick
- coordinate system
- frame encoding metadata
- record counts
- capability flags
- relative file paths

### `run_summary.json`

Human-scale summary for reports and dashboards.

This stays compatible with the existing visualization output.

### `network_nodes.json`

Static node scene records.

Each record contains:

- `node_id`
- `x`
- `y`

### `network_edges.json`

Static directed edge scene records.

Each record contains:

- `edge_id`
- `u`
- `v`
- `key`
- `length_m`
- `ff_time_sec`
- `speed_kph`
- `lanes_est`
- `capacity_veh_per_hour`

This file is the renderer's source of road topology and static road properties.

Identity rule:

- if the simulation edge already has a canonical `edge_id`, that value is reused
- if the edge has no canonical `edge_id`, the visualization layer assigns a stable synthetic negative ID

### `tick_metrics.json`

Aggregate simulation state per tick.

Each record contains:

- `tick`
- `sim_time_s`
- `waiting`
- `at_node`
- `in_transit`
- `in_queue`
- `active_agents`
- `evacuated`
- `trapped`

### `timeline_events.json`

Discrete events that should appear as annotations in replay.

For protocol v0 this includes:

- flood events
- scheduled interventions

Each record contains:

- `tick`
- `source`
- `event_type`
- `edge_id`
- `from_node`
- `to_node`
- `factor`
- `label`

### `edge_state_frames.json`

Per-tick dynamic edge state.

Target record shape:

- `tick`
- `edge_id`
- `occupancy`
- `queue_count`
- `speed_multiplier`
- `capacity_multiplier`
- `is_closed`

Encoding rule:

- this file is sparse by tick
- omitted edges for a given tick imply default dynamic state:
  - `occupancy = 0`
  - `queue_count = 0`
  - `speed_multiplier = 1.0`
  - `capacity_multiplier = 1.0`
  - `is_closed = false`

### `packet_state_frames.json`

Per-tick packet state.

Target record shape:

- `tick`
- `agent_id`
- `status`
- `num_vehicles`
- `current_node_id`
- `edge_id`
- `remaining_ticks`

This is packet-level, not individual-vehicle-level.
Future renderers may synthesize multiple visible cars from one packet if needed.

In the current milestone this file may be empty because the engine does not yet record historical packet state snapshots.

## Capability Flags

The manifest must explicitly declare which data is present for the run.

Protocol v0 uses these flags:

- `network_scene`
- `tick_metrics`
- `timeline_events`
- `edge_state_frames`
- `packet_state_frames`
- `live_stream_supported`

This lets renderers degrade gracefully instead of guessing.

## Growth Rules

Protocol evolution rules:

1. New optional fields may be added without breaking readers.
2. Existing field meanings must not change silently.
3. New files should be declared through manifest capabilities.
4. Renderer-specific data belongs in a renderer cache layer, not in the simulator protocol.

## Immediate Scope

This first implementation slice should deliver:

- documented protocol
- Python schemas for the bundle
- exporter for static scene, tick metrics, and timeline events
- placeholder exports for edge and packet frames

The next milestone should add:

- per-tick edge frame recording
- per-tick packet frame recording
- a minimal native renderer spike that loads the bundle
