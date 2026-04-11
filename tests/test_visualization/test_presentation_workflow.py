from __future__ import annotations

import json
from pathlib import Path

from flood_evac.visualization.presentation import initialize_presentation_bundle


def test_initialize_presentation_bundle_writes_manifest(tmp_path) -> None:
    replay_bundle = tmp_path / "replay" / "run_demo"
    scene_bundle = tmp_path / "scenes" / "demo_scene"
    replay_bundle.mkdir(parents=True)
    scene_bundle.mkdir(parents=True)

    (replay_bundle / "manifest.json").write_text(
        json.dumps(
            {
                "scenario_id": "visualization_demo",
                "artifacts": {},
                "capabilities": {},
            }
        ),
        encoding="utf-8",
    )

    result = initialize_presentation_bundle(
        replay_bundle,
        scene_bundle,
        output_root=tmp_path / "presentations",
    )

    manifest_path = result.output_dir / "presentation_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert result.presentation_id == "visualization_demo_unity"
    assert manifest["renderer_target"] == "unity"
    assert manifest["replay_bundle_dir"] == str(replay_bundle.resolve())
    assert manifest["scene_bundle_dir"] == str(scene_bundle.resolve())
