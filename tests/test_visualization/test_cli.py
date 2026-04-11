from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from flood_evac.visualization import cli


def test_demo_viewer_uses_default_demo_config_and_launches_bundle(tmp_path, monkeypatch, capsys) -> None:
    bundle_dir = tmp_path / "run_demo"
    bundle_dir.mkdir()

    captured: dict[str, object] = {}

    def fake_export(config: str, *, output_root: str):
        captured["config"] = config
        captured["output_root"] = output_root
        return SimpleNamespace(
            output_dir=bundle_dir,
            scenario_id="visualization_demo",
            simulation_result=SimpleNamespace(
                total_evacuated=6,
                total_trapped=0,
                clearance_time=28,
            ),
        )

    def fake_build(bundle: Path, *, headless: bool, quit_after: int | None):
        captured["build_bundle"] = bundle
        captured["build_headless"] = headless
        captured["build_quit_after"] = quit_after
        return ["godot", "--bundle", str(bundle)]

    def fake_launch(bundle: Path, *, headless: bool, quit_after: int | None, wait: bool):
        captured["launch_bundle"] = bundle
        captured["launch_headless"] = headless
        captured["launch_quit_after"] = quit_after
        captured["launch_wait"] = wait
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli, "run_replay_export_from_scenario", fake_export)
    monkeypatch.setattr(cli, "build_godot_viewer_command", fake_build)
    monkeypatch.setattr(cli, "launch_godot_viewer", fake_launch)

    cli.main(["demo-viewer", "--headless", "--quit-after", "1"])

    output = capsys.readouterr().out
    assert Path(str(captured["config"])) == cli._default_demo_config()
    assert captured["output_root"] == "outputs/replay"
    assert captured["build_bundle"] == bundle_dir
    assert captured["build_headless"] is True
    assert captured["build_quit_after"] == 1
    assert captured["launch_bundle"] == bundle_dir
    assert captured["launch_headless"] is True
    assert captured["launch_quit_after"] == 1
    assert captured["launch_wait"] is True
    assert "[OK] replay bundle:" in output
    assert "[OK] launching Godot:" in output


def test_demo_viewer_allows_overriding_config_and_output_root(tmp_path, monkeypatch) -> None:
    config_path = tmp_path / "custom_demo.yaml"
    output_root = tmp_path / "custom_outputs"
    captured: dict[str, object] = {}

    def fake_export(config: str, *, output_root: str):
        captured["config"] = config
        captured["output_root"] = output_root
        return SimpleNamespace(
            output_dir=tmp_path / "run_custom",
            scenario_id="custom_demo",
            simulation_result=SimpleNamespace(
                total_evacuated=1,
                total_trapped=0,
                clearance_time=3,
            ),
        )

    monkeypatch.setattr(cli, "run_replay_export_from_scenario", fake_export)
    monkeypatch.setattr(cli, "build_godot_viewer_command", lambda *args, **kwargs: ["godot"])
    monkeypatch.setattr(cli, "launch_godot_viewer", lambda *args, **kwargs: None)

    cli.main(
        [
            "demo-viewer",
            "--config",
            str(config_path),
            "--output-root",
            str(output_root),
        ]
    )

    assert captured["config"] == str(config_path)
    assert captured["output_root"] == str(output_root)
