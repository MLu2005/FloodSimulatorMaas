from __future__ import annotations

import argparse
from dataclasses import replace

from flood_evac.risk_models.model2_scenario_network_impact.config import Model2Config
from flood_evac.risk_models.model2_scenario_network_impact.model import run_scenario_network_impact


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Model 2 scenario-aware network flood impact model.")
    parser.add_argument("--nodes", default=None, help="Path to nodes parquet.")
    parser.add_argument("--edges", default=None, help="Path to edges parquet.")
    parser.add_argument("--model1-nodes", default=None, help="Path to Model 1 node susceptibility parquet.")
    parser.add_argument("--model1-edges", default=None, help="Path to Model 1 edge susceptibility parquet.")
    parser.add_argument("--water", default=None, help="Optional water layer parquet path (fallback for missing fields).")
    parser.add_argument("--config", default=None, help="Optional YAML config for Model 2.")
    parser.add_argument("--output-dir", default=None, help="Output directory override.")
    parser.add_argument(
        "--scenarios",
        default=None,
        help="Comma-separated scenario names to run. Defaults to all scenarios in config.",
    )
    parser.add_argument(
        "--export-geojson",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable GeoJSON export.",
    )
    parser.add_argument(
        "--export-preview-png",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable preview PNG export.",
    )
    return parser.parse_args()


def _apply_cli_overrides(cfg: Model2Config, args: argparse.Namespace) -> Model2Config:
    updated = cfg
    if args.nodes:
        updated = replace(updated, node_input_candidates=(args.nodes,))
    if args.edges:
        updated = replace(updated, edge_input_candidates=(args.edges,))
    if args.model1_nodes:
        updated = replace(updated, model1_nodes_input_candidates=(args.model1_nodes,))
    if args.model1_edges:
        updated = replace(updated, model1_edges_input_candidates=(args.model1_edges,))
    if args.water:
        updated = replace(updated, water_input_candidates=(args.water,))
    if args.output_dir:
        updated = replace(updated, output_dir=args.output_dir)
    if args.scenarios:
        selected = tuple([x.strip() for x in str(args.scenarios).split(",") if x.strip()])
        updated = replace(updated, selected_scenarios=selected)
    if args.export_geojson is not None:
        updated = replace(updated, export_geojson=bool(args.export_geojson))
    if args.export_preview_png is not None:
        updated = replace(updated, export_preview_png=bool(args.export_preview_png))
    updated.validate()
    return updated


def main() -> None:
    args = _parse_args()
    cfg = Model2Config.from_yaml(args.config) if args.config else Model2Config()
    cfg = _apply_cli_overrides(cfg, args)
    result = run_scenario_network_impact(cfg)
    print(f"[OK] {result.model_name}: processed {result.num_edges} scenario-edge rows, outputs at {result.output_path}")


if __name__ == "__main__":
    main()

