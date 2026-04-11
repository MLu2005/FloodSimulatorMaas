from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PresentationCapabilities:
    static_scene: bool = True
    replay_bundle: bool = True
    road_overlays: bool = True
    vehicle_instances: bool = False
    cinematic_cameras: bool = False
    live_stream_supported: bool = False


@dataclass
class PresentationArtifacts:
    replay_manifest: str = "manifest.json"
    scene_manifest: str = "scene_manifest.json"
    static_scene: str = "static_scene.glb"
    road_bindings: str = "road_bindings.json"
    node_bindings: str = "node_bindings.json"


@dataclass
class PresentationManifest:
    presentation_protocol_version: str
    presentation_id: str
    renderer_target: str = "unity"
    scene_bundle_dir: str = ""
    replay_bundle_dir: str = ""
    unit_scale_meters: float = 1.0
    capabilities: PresentationCapabilities = field(default_factory=PresentationCapabilities)
    artifacts: PresentationArtifacts = field(default_factory=PresentationArtifacts)
