# Unity Viewer

This directory is the scaffold for the presentation-grade visualization client.

Current role:

- hold the Unity-facing project layout
- define the first runtime loader scripts
- keep presentation visualization work under `src/flood_evac/visualization`

Current status:

- Python-side replay, scene, and presentation manifests already exist
- Unity Editor project files are not generated here yet
- the C# loader scripts are provided as the first bootstrap layer

Expected runtime entry file:

- `Assets/Scripts/Bootstrap/PresentationBootstrap.cs`

Expected first input:

- `Assets/StreamingAssets/presentation_manifest_path.txt`

That file should contain the absolute path to:

- `outputs/presentations/<presentation_id>/presentation_manifest.json`

See also:

- `docs/presentation_visualization_architecture.md`
- `docs/presentation_scene_protocol_v0.md`
- `docs/unity_viewer_bootstrap.md`
