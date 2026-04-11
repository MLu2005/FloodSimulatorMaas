from __future__ import annotations

import argparse
from pathlib import Path

from .godot_launcher import build_godot_viewer_command, launch_godot_viewer
from .native.prepare import prepare_native_scene_from_bundle
from .plots import render_evacuation_curve
from .replay.workflow import run_replay_export_from_scenario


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
        print(f"[OK] wrote {output_path}")
        return

    if args.command == "export-replay":
        export_result = run_replay_export_from_scenario(
            args.config,
            output_root=args.output_root,
        )
        result = export_result.simulation_result
        print(f"[OK] replay bundle: {export_result.output_dir}")
        print(f"[OK] scenario: {export_result.scenario_id}")
        print(f"[OK] evacuated: {result.total_evacuated}")
        print(f"[OK] trapped: {result.total_trapped}")
        print(f"[OK] clearance_time: {result.clearance_time}")
        return

    if args.command == "prepare-native-scene":
        output_path = prepare_native_scene_from_bundle(
            args.bundle,
            output_path=Path(args.output) if args.output else None,
        )
        print(f"[OK] native scene: {output_path}")
        return

    if args.command == "launch-godot-viewer":
        command = build_godot_viewer_command(
            args.bundle,
            headless=args.headless,
            quit_after=args.quit_after,
        )
        print("[OK] launching Godot:")
        print(" ".join(command))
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
