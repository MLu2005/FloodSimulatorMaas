from __future__ import annotations

import argparse
from pathlib import Path

from .godot_launcher import build_godot_viewer_command, launch_godot_viewer
from .native.prepare import prepare_native_scene_from_bundle
from .plots import render_evacuation_curve
from .presentation.workflow import initialize_presentation_bundle
from .replay.workflow import run_replay_export_from_scenario
from .scene_builder.workflow import initialize_scene_bundle_from_replay


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _default_demo_config() -> Path:
    return _repo_root() / "scenarios" / "visualization_demo.yaml"


def _print_export_summary(export_result) -> None:
    result = export_result.simulation_result
    print(f"[OK] replay bundle: {export_result.output_dir}", flush=True)
    print(f"[OK] scenario: {export_result.scenario_id}", flush=True)
    print(f"[OK] evacuated: {result.total_evacuated}", flush=True)
    print(f"[OK] trapped: {result.total_trapped}", flush=True)
    print(f"[OK] clearance_time: {result.clearance_time}", flush=True)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Visualization CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    plot_parser = subparsers.add_parser("plot-evacuation-curve", help="Render evacuation curve")
    plot_parser.add_argument("--tick-series", required=True, help="Path to tick_series.csv")
    plot_parser.add_argument("--output", required=True, help="Path to output PNG")

    replay_parser = subparsers.add_parser("export-replay", help="Run a scenario and export a replay bundle")
    replay_parser.add_argument("--config", required=True, help="Path to scenario YAML")
    replay_parser.add_argument(
        "--output-root",
        default="outputs/replay",
        help="Base directory where the replay run folder will be created",
    )

    demo_parser = subparsers.add_parser(
        "demo-viewer",
        help="Export the demo replay bundle and open it in the Godot viewer",
    )
    demo_parser.add_argument(
        "--config",
        default=str(_default_demo_config()),
        help="Path to scenario YAML (defaults to scenarios/visualization_demo.yaml)",
    )
    demo_parser.add_argument(
        "--output-root",
        default="outputs/replay",
        help="Base directory where the replay run folder will be created",
    )
    demo_parser.add_argument(
        "--headless",
        action="store_true",
        help="Run the viewer in headless mode",
    )
    demo_parser.add_argument(
        "--quit-after",
        type=int,
        default=None,
        help="Quit Godot after N iterations (useful with --headless)",
    )

    native_parser = subparsers.add_parser(
        "prepare-native-scene",
        help="Convert a replay bundle into a renderer-friendly native scene file",
    )
    native_parser.add_argument("--bundle", required=True, help="Path to replay bundle directory")
    native_parser.add_argument(
        "--output",
        default=None,
        help="Optional path to write native_scene.json (defaults inside bundle dir)",
    )

    scene_parser = subparsers.add_parser(
        "init-scene-bundle",
        help="Create a presentation scene bundle scaffold from a replay bundle",
    )
    scene_parser.add_argument("--bundle", required=True, help="Path to replay bundle directory")
    scene_parser.add_argument(
        "--output-root",
        default="outputs/scenes",
        help="Base directory where the scene bundle folder will be created",
    )
    scene_parser.add_argument(
        "--scene-id",
        default=None,
        help="Optional scene bundle identifier (defaults to <scenario_id>_scene)",
    )
    scene_parser.add_argument(
        "--generator",
        default="osm2world",
        help="Static scene generator label to record in the manifest",
    )

    presentation_parser = subparsers.add_parser(
        "init-presentation-bundle",
        help="Create a presentation bundle that links a replay bundle and a scene bundle",
    )
    presentation_parser.add_argument("--replay-bundle", required=True, help="Path to replay bundle directory")
    presentation_parser.add_argument("--scene-bundle", required=True, help="Path to scene bundle directory")
    presentation_parser.add_argument(
        "--output-root",
        default="outputs/presentations",
        help="Base directory where the presentation bundle folder will be created",
    )
    presentation_parser.add_argument(
        "--presentation-id",
        default=None,
        help="Optional presentation identifier (defaults to <scenario_id>_unity)",
    )
    presentation_parser.add_argument(
        "--renderer-target",
        default="unity",
        help="Renderer target label to record in the manifest",
    )

    godot_parser = subparsers.add_parser(
        "launch-godot-viewer",
        help="Launch the Godot replay viewer for a bundle",
    )
    godot_parser.add_argument("--bundle", required=True, help="Path to replay bundle directory")
    godot_parser.add_argument(
        "--headless",
        action="store_true",
        help="Run the viewer in headless mode",
    )
    godot_parser.add_argument(
        "--quit-after",
        type=int,
        default=None,
        help="Quit Godot after N iterations (useful with --headless)",
    )

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "plot-evacuation-curve":
        output_path = render_evacuation_curve(args.tick_series, args.output)
        print(f"[OK] wrote {output_path}", flush=True)
        return

    if args.command == "export-replay":
        export_result = run_replay_export_from_scenario(
            args.config,
            output_root=args.output_root,
        )
        _print_export_summary(export_result)
        return

    if args.command == "demo-viewer":
        export_result = run_replay_export_from_scenario(
            args.config,
            output_root=args.output_root,
        )
        _print_export_summary(export_result)
        command = build_godot_viewer_command(
            export_result.output_dir,
            headless=args.headless,
            quit_after=args.quit_after,
        )
        print("[OK] launching Godot:", flush=True)
        print(" ".join(command), flush=True)
        launch_godot_viewer(
            export_result.output_dir,
            headless=args.headless,
            quit_after=args.quit_after,
            wait=True,
        )
        return

    if args.command == "prepare-native-scene":
        output_path = prepare_native_scene_from_bundle(
            args.bundle,
            output_path=Path(args.output) if args.output else None,
        )
        print(f"[OK] native scene: {output_path}", flush=True)
        return

    if args.command == "init-scene-bundle":
        result = initialize_scene_bundle_from_replay(
            args.bundle,
            output_root=args.output_root,
            scene_id=args.scene_id,
            generator=args.generator,
        )
        print(f"[OK] scene bundle: {result.output_dir}", flush=True)
        print(f"[OK] scene id: {result.scene_id}", flush=True)
        print(f"[OK] generator: {result.manifest.generator}", flush=True)
        print(f"[OK] road bindings: {result.manifest.road_binding_count}", flush=True)
        print(f"[OK] node bindings: {result.manifest.node_binding_count}", flush=True)
        print("[OK] static scene mesh pending: static_scene.glb not generated yet", flush=True)
        return

    if args.command == "init-presentation-bundle":
        result = initialize_presentation_bundle(
            args.replay_bundle,
            args.scene_bundle,
            output_root=args.output_root,
            presentation_id=args.presentation_id,
            renderer_target=args.renderer_target,
        )
        print(f"[OK] presentation bundle: {result.output_dir}", flush=True)
        print(f"[OK] presentation id: {result.presentation_id}", flush=True)
        print(f"[OK] renderer target: {result.manifest.renderer_target}", flush=True)
        print(f"[OK] replay bundle: {result.manifest.replay_bundle_dir}", flush=True)
        print(f"[OK] scene bundle: {result.manifest.scene_bundle_dir}", flush=True)
        return

    if args.command == "launch-godot-viewer":
        command = build_godot_viewer_command(
            args.bundle,
            headless=args.headless,
            quit_after=args.quit_after,
        )
        print("[OK] launching Godot:", flush=True)
        print(" ".join(command), flush=True)
        launch_godot_viewer(
            args.bundle,
            headless=args.headless,
            quit_after=args.quit_after,
            wait=True,
        )
        return

    raise ValueError(f"Unknown command: {args.command}")


if __name__ == "__main__":
    main()
