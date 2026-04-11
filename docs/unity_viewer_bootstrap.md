# Unity Viewer Bootstrap

## Purpose

This note defines the first Unity-side bootstrap for the presentation viewer.

The goal is not to finish the renderer yet.
The goal is to make the handoff from Python deterministic:

- replay bundle exists
- scene bundle exists
- presentation manifest exists
- Unity knows exactly what to load first

## Current Position

The Python side now produces:

- replay bundles in `outputs/replay/...`
- scene bundles in `outputs/scenes/...`
- presentation bundles in `outputs/presentations/...`

The Unity viewer should start from:

- `presentation_manifest.json`

That manifest tells the Unity runtime where the scene bundle and replay bundle live.

## Unity Project Location

The Unity-facing scaffold lives in:

- `src/flood_evac/visualization/unity_viewer`

This keeps all visualization work under the same top-level package area, even though Unity itself is not a Python package.

## First Runtime Responsibilities

### 1. Read presentation manifest

Input:

- path to `presentation_manifest.json`

Responsibilities:

- load renderer target
- resolve replay bundle path
- resolve scene bundle path

### 2. Read scene bundle

Input:

- `scene_manifest.json`
- `road_bindings.json`
- `node_bindings.json`

Responsibilities:

- load road anchors
- load node anchors
- prepare authoritative movement geometry

### 3. Read replay bundle

Input:

- `manifest.json`
- `tick_metrics.json`
- `timeline_events.json`
- `edge_state_frames.json`
- `packet_state_frames.json`

Responsibilities:

- timeline playback
- edge overlays
- event overlays
- packet/vehicle placement

### 4. Static scene asset

Later input:

- `static_scene.glb`

This is intentionally not required for the first loader bootstrap.
The first Unity loader can already validate the whole data pipeline before scene mesh import exists.

## First Unity Milestone

The first Unity milestone should do exactly this:

1. open a simple Unity scene
2. attach a bootstrap MonoBehaviour
3. let it read `Assets/StreamingAssets/presentation_manifest_path.txt`
4. log successful loading of:
   - presentation manifest
   - scene manifest
   - road bindings
   - node bindings
   - replay manifest
   - timeline data
5. draw a minimal debug preview:
   - top-down framed main camera
   - road centerlines
   - node markers
   - event markers

This is enough to prove the Unity handoff is correct before importing real city meshes.

## Why This Is The Right Next Step

It avoids two common mistakes:

1. importing pretty assets before the runtime contract is stable
2. binding Unity code directly to ad hoc file paths

The Unity viewer should depend on:

- presentation manifest
- scene manifest
- replay manifest

not on hardcoded folder assumptions.

## Immediate Follow-Up

After this bootstrap works:

1. add glTF scene import
2. map edge IDs to visible road objects
3. render selected edge overlays
4. render packet markers
5. add timeline controls
