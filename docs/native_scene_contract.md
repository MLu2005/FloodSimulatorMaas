# Native Scene Contract

## Purpose

`native_scene.json` is a renderer-facing derived artifact built from a replay bundle.

It exists so a native renderer does not need to:

- understand simulator coordinate conventions
- parse raw network node coordinates into world transforms itself
- derive edge line segments from node records at load time

## Source

It is produced from a replay bundle by:

- `flood_evac.visualization.native.prepare.prepare_native_scene_from_bundle`

## File Role

This file contains the static scene only.

It does not contain:

- per-tick edge state
- per-tick packet state
- playback controls

Those still come from the replay bundle artifacts.

## Top-Level Fields

- `scenario_id`
- `coordinate_system`
- `transform`
- `bounds`
- `nodes`
- `edges`

## Coordinate Convention

The current native contract uses:

- projected simulation `x` -> world `x`
- projected simulation `y` -> world `z`
- world `y` is vertical and currently fixed by `vertical_offset`

This matches a common native 3D convention where the ground plane is `x/z`.

## Transform

`transform` currently includes:

- `scale`
- `center_scene`
- `vertical_offset`

Current default behavior:

- center the full scene around world origin
- keep scale at `1.0`
- place the road plane at `world_y = 0.0`

## Bounds

`bounds` provides:

- `min_x`
- `max_x`
- `min_z`
- `max_z`
- `width`
- `depth`

This lets a renderer:

- size a terrain plane
- place a camera
- tune fog / clipping / culling defaults

## Nodes

Each node record contains:

- `node_id`
- `world_x`
- `world_y`
- `world_z`

## Edges

Each edge record contains:

- `edge_id`
- `u`
- `v`
- `key`
- `start_x`
- `start_y`
- `start_z`
- `end_x`
- `end_y`
- `end_z`
- `length_m`
- `ff_time_sec`
- `speed_kph`
- `lanes_est`
- `capacity_veh_per_hour`
- `highway`

This is enough for an initial renderer to:

- draw road segments
- vary width by `lanes_est`
- color by static class or dynamic replay state

## Intended Use

The first native renderer should load:

1. `native_scene.json`
2. `manifest.json`
3. `edge_state_frames.json`
4. `packet_state_frames.json`
5. `tick_metrics.json`

That is enough for:

- static road rendering
- packet playback
- hazard overlays
- timeline UI
