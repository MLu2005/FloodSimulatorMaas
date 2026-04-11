# Presentation Visualization Architecture

## Purpose

This document replaces the assumption that one renderer can serve every visualization need.

The current Godot viewer remains useful, but only as a:

- debug viewer
- replay inspection tool
- protocol validation client

It is not the right foundation for the final presentation-grade 3D product.

The presentation product needs a different pipeline:

- proper static city scene
- clear road and intersection geometry
- buildings, terrain, land cover, and water where available
- vehicle movement rendered on top of that scene
- overlays for congestion, closures, hazards, and interventions

## Root Cause Of The Failed Visual Look

The raw-edge renderer failed for structural reasons:

1. It renders simulation edges as geometry.
2. Simulation edges are graph links, not city meshes.
3. A city scene needs road surfaces, intersections, blocks, and landmarks.
4. Clickability and readability were coupled to the same primitive widths.
5. The same client was trying to be both a debugger and a showcase renderer.

The final presentation viewer must stop rendering the graph directly as the world.

## Product Split

### Track 1: Debug Viewer

Renderer:

- Godot viewer already in the repo

Purpose:

- inspect replay bundles quickly
- verify edge state and packet state exports
- test timeline behavior
- inspect selected edges and events

Characteristics:

- abstract rendering is acceptable
- fast iteration matters more than realism
- supports protocol evolution and regression checks

### Track 2: Presentation Viewer

Renderer:

- Godot is the long-term target

Purpose:

- present scenarios with believable 3D city context
- support dense animation and future live streaming
- grow toward a product-quality visualization client

Characteristics:

- static world is scene-based, not graph-based
- movement is bound to road anchors or splines
- overlays remain simulation-driven
- visual quality and camera behavior matter

## Tool Roles

### What We Build Ourselves

- simulation export protocol
- replay bundle format
- scene binding format
- viewer controls
- inspection and analytics UI
- road overlay logic
- vehicle movement/interpolation logic
- live stream protocol later

### What Third-Party Tools Can Do

- `OSM2World`: generate static city mesh from OSM
- Godot import pipeline or glTF import tools: bring static scene assets into the renderer
- optional engine packages: rendering/runtime infrastructure only

Third-party tools must not become the main product surface.
They are build-time or engine-level infrastructure.

## Target Pipeline

```text
Python simulator
  -> replay bundle
  -> scene build job

scene build job
  -> static_scene.glb
  -> scene_manifest.json
  -> road_bindings.json
  -> node_bindings.json

presentation viewer
  -> loads replay bundle
  -> loads static scene
  -> binds edge/node IDs to scene anchors
  -> animates vehicles and overlays
```

## Key Rule: Two Sources Of Truth

The presentation pipeline needs two distinct geometry layers:

### Visible scene geometry

Used for:

- roads
- intersections
- buildings
- terrain
- water
- foliage

Source:

- generated static scene assets

### Authoritative movement and interaction geometry

Used for:

- vehicle placement and interpolation
- edge highlighting
- picking/clicking
- overlay placement

Source:

- our own road and node binding files

This rule prevents imported scene meshes from becoming the only movement authority.
That is important because imported meshes may look good while still being unsuitable for exact movement logic.

## Package Layout

Visualization remains the main home for this work.

```text
src/flood_evac/visualization/
  replay/
  native/
  godot_viewer/
  scene_builder/
  presentation/
```

### `scene_builder`

Responsibilities:

- describe offline static-scene build jobs
- define scene manifest and binding artifacts
- support OSM2World-based generation

### `presentation`

Responsibilities:

- define engine-facing presentation bundle metadata
- define how a replay bundle links to a scene bundle
- define rendering capabilities expected by a presentation client

## First Milestones

### Milestone A

- keep Godot viewer as debug client
- stop treating it as the final presentation path

### Milestone B

- define scene manifest format
- define road and node binding files
- define presentation manifest that links replay and scene bundles

### Milestone C

- build a small-district scene with OSM2World
- import it into Godot
- bind a handful of edges and nodes
- play packet movement on top of that scene

### Milestone D

- add camera modes
- add road overlays
- add instanced vehicle visuals
- add larger scenario support

## Current Decision

The current recommended direction is:

- keep Godot for debug replay
- treat the Unity work as an archived spike/reference path
- build the presentation track around Godot
- use OSM2World for static city generation
- keep all runtime logic and interfaces under our own control
