from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from flood_evac.visualization import cli


def test_init_scene_bundle_cli_prints_summary(tmp_path, monkeypatch, capsys) -> None:
    output_dir = tmp_path / "outputs" / "scenes" / "demo_scene"
    captured: dict[str, object] = {}

    def fake_init(bundle: str, *, output_root: str, scene_id: str | None, generator: str):
        captured["bundle"] = bundle
        captured["output_root"] = output_root
        captured["scene_id"] = scene_id
        captured["generator"] = generator
        return SimpleNamespace(
            output_dir=output_dir,
            scene_id="demo_scene",
            manifest=SimpleNamespace(
                generator="osm2world",
                road_binding_count=2,
                node_binding_count=3,
            ),
        )

    monkeypatch.setattr(cli, "initialize_scene_bundle_from_replay", fake_init)

    cli.main(["init-scene-bundle", "--bundle", "outputs/replay/run_demo"])

    output = capsys.readouterr().out
    assert captured["bundle"] == "outputs/replay/run_demo"
    assert captured["output_root"] == "outputs/scenes"
    assert captured["scene_id"] is None
    assert captured["generator"] == "osm2world"
    assert "[OK] scene bundle:" in output
    assert "[OK] road bindings: 2" in output
    assert "static_scene.glb not generated yet" in output
