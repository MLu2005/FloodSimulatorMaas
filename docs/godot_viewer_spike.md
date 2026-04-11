# Godot Viewer Spike

## Purpose

This is the first native renderer spike for the visualization system.

It is intentionally narrow:

- load one replay bundle
- load one native static scene
- render road geometry
- render packet playback
- support simple tick playback

## Project Location

The Godot project lives in:

- `src/flood_evac/visualization/godot_viewer`

## Inputs

The viewer expects a replay bundle directory containing:

- `manifest.json`
- `native_scene.json`
- `tick_metrics.json`
- `edge_state_frames.json`
- `packet_state_frames.json`

## Generate A Bundle

Export the demo replay:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli export-replay --config scenarios/visualization_demo.yaml --output-root outputs/replay
```

Prepare the native static scene:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli prepare-native-scene --bundle outputs/replay/run_YYYYMMDD_HHMMSS
```

## Run The Viewer

From the repo root:

```powershell
godot --path src/flood_evac/visualization/godot_viewer -- --bundle outputs/replay/run_YYYYMMDD_HHMMSS
```

Or through the visualization CLI:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli launch-godot-viewer --bundle outputs/replay/run_YYYYMMDD_HHMMSS
```

## One-Command Demo

To export the demo scenario and launch the viewer in one step:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli demo-viewer
```

This command accepts the same viewer flags when needed:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli demo-viewer --headless --quit-after 1
```

## Headless Verification

This is useful to verify the loader path without opening the full window:

```powershell
godot --headless --path src/flood_evac/visualization/godot_viewer --quit-after 1 -- --bundle outputs/replay/run_YYYYMMDD_HHMMSS
```

Or:

```powershell
$env:PYTHONPATH='src'
py -m flood_evac.visualization.cli launch-godot-viewer --bundle outputs/replay/run_YYYYMMDD_HHMMSS --headless --quit-after 1
```

The script prints a summary when bundle loading succeeds.

## Current Behavior

- roads are rendered as box segments in world `x/z`
- packets are rendered as spheres
- road colors react to current edge state
- packet colors react to packet status
- hazard/intervention markers appear on affected edges
- current and upcoming events are listed in the side panel
- playback loops automatically
- `Space` toggles play/pause
- `Left` and `Right` step the timeline when paused
- on-screen controls provide play/pause, stepping, timeline scrubbing, and speed changes

## Known Limits

- no terrain yet
- no buildings yet
- packet interpolation uses a simple free-flow estimate
- no UI timeline widget yet
- no live streaming yet
