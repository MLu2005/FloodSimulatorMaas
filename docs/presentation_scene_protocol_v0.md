# Presentation Scene Protocol v0

## Purpose

This protocol defines the static-scene side of the presentation viewer.

It complements the replay bundle.
The replay bundle describes what happened in the simulation.
The scene protocol describes what 3D world the viewer should render and how simulation IDs bind into that world.

## Design Rules

1. The static city scene is separate from the replay bundle.
2. Visible world geometry must not be the only source of movement truth.
3. Edge and node identifiers must stay stable across debug and presentation viewers.
4. Scene generation tools may change without breaking replay bundles.
5. Viewer engines may change without changing simulation semantics.

## Scene Bundle Layout

```text
scene_x/
  scene_manifest.json
  static_scene.glb
  road_bindings.json
  node_bindings.json
```

## File Roles

### `scene_manifest.json`

Bundle-level metadata for the static world.

Fields:

- `scene_protocol_version`
- `scene_id`
- `generator`
- `generator_version`
- `source_crs`
- `scene_origin_x`
- `scene_origin_y`
- `world_up_axis`
- `unit_scale_meters`
- `has_buildings`
- `has_terrain`
- `has_water`
- `has_vegetation`
- `artifacts`

### `static_scene.glb`

The visible scene asset imported into the renderer.

It may contain:

- roads
- intersections
- buildings
- terrain
- land cover
- water
- decorative assets

This file is not the authoritative movement graph.

### `road_bindings.json`

Maps simulation `edge_id` values to road anchors usable by the presentation viewer.

Each record contains:

- `edge_id`
- `anchor_id`
- `road_class`
- `lane_count_visual`
- `click_radius_m`
- `centerline`

`centerline` is an ordered list of world-space 3D points.

This file is the authoritative source for:

- edge selection
- overlay placement
- vehicle interpolation on the road

### `node_bindings.json`

Maps simulation `node_id` values to intersection anchors usable by the presentation viewer.

Each record contains:

- `node_id`
- `anchor_id`
- `position`
- `intersection_radius_m`

This file is the authoritative source for:

- node-level placement
- node-centered effects
- packet placement when an agent is waiting at a node

## Relationship To Replay Bundle

The presentation viewer needs both:

- a replay bundle
- a scene bundle

The replay bundle and scene bundle are linked by shared simulation IDs:

- `edge_id`
- `node_id`

The viewer must never infer bindings from visual meshes alone.

## Growth Rules

Future protocol versions may add:

- lane-level bindings
- camera bookmarks
- named landmarks
- flood mesh anchors
- terrain probes
- building IDs for event placement

But `edge_id` and `node_id` bindings remain the baseline contract.
