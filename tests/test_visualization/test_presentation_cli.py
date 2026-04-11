from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from flood_evac.visualization import cli


def test_init_presentation_bundle_cli_prints_summary(tmp_path, monkeypatch, capsys) -> None:
    output_dir = tmp_path / "outputs" / "presentations" / "demo"
    captured: dict[str, object] = {}

    def fake_init(
        replay_bundle: str,
        scene_bundle: str,
        *,
        output_root: str,
        presentation_id: str | None,
        renderer_target: str,
    ):
        captured["replay_bundle"] = replay_bundle
        captured["scene_bundle"] = scene_bundle
        captured["output_root"] = output_root
        captured["presentation_id"] = presentation_id
        captured["renderer_target"] = renderer_target
        return SimpleNamespace(
            output_dir=output_dir,
            presentation_id="demo",
            manifest=SimpleNamespace(
                renderer_target="unity",
                replay_bundle_dir=replay_bundle,
                scene_bundle_dir=scene_bundle,
            ),
        )

    monkeypatch.setattr(cli, "initialize_presentation_bundle", fake_init)

    cli.main(
        [
            "init-presentation-bundle",
            "--replay-bundle",
            "outputs/replay/run_demo",
            "--scene-bundle",
            "outputs/scenes/demo_scene",
        ]
    )

    output = capsys.readouterr().out
    assert captured["replay_bundle"] == "outputs/replay/run_demo"
    assert captured["scene_bundle"] == "outputs/scenes/demo_scene"
    assert captured["output_root"] == "outputs/presentations"
    assert captured["presentation_id"] is None
    assert captured["renderer_target"] == "unity"
    assert "[OK] presentation bundle:" in output
    assert "[OK] renderer target: unity" in output
