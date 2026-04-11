from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from flood_evac.visualization.presentation.schemas import PresentationManifest
from flood_evac.visualization.replay.bundle import ReplayBundle


@dataclass(frozen=True)
class PresentationBundleInitResult:
    output_dir: Path
    presentation_id: str
    manifest: PresentationManifest


def initialize_presentation_bundle(
    replay_bundle_dir: str | Path,
    scene_bundle_dir: str | Path,
    *,
    output_root: str | Path = "outputs/presentations",
    presentation_id: str | None = None,
    renderer_target: str = "unity",
) -> PresentationBundleInitResult:
    replay_bundle_path = Path(replay_bundle_dir).resolve()
    replay_bundle = ReplayBundle.load(replay_bundle_path)
    scene_bundle_dir = Path(scene_bundle_dir).resolve()
    output_root = Path(output_root).resolve()

    resolved_presentation_id = presentation_id or f"{replay_bundle.scenario_id}_{renderer_target}"
    output_dir = output_root / resolved_presentation_id
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = PresentationManifest(
        presentation_protocol_version="0.1.0",
        presentation_id=resolved_presentation_id,
        renderer_target=renderer_target,
        scene_bundle_dir=str(scene_bundle_dir),
        replay_bundle_dir=str(replay_bundle_path),
    )

    manifest_path = output_dir / "presentation_manifest.json"
    with manifest_path.open("w", encoding="utf-8") as handle:
        json.dump(asdict(manifest), handle, indent=2)
        handle.write("\n")

    return PresentationBundleInitResult(
        output_dir=output_dir,
        presentation_id=resolved_presentation_id,
        manifest=manifest,
    )
