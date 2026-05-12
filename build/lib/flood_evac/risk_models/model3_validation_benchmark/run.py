from __future__ import annotations

import argparse
from dataclasses import replace

from flood_evac.risk_models.model3_validation_benchmark.config import Model3Config
from flood_evac.risk_models.model3_validation_benchmark.model import run_validation_benchmark


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Model 3 validation/benchmarking against reference flood labels.")
    parser.add_argument("--model1-nodes", default=None, help="Path to Model 1 node susceptibility parquet.")
    parser.add_argument("--model1-edges", default=None, help="Path to Model 1 edge susceptibility parquet.")
    parser.add_argument("--model2-nodes", default=None, help="Path to Model 2 node scenario impact parquet.")
    parser.add_argument("--model2-edges", default=None, help="Path to Model 2 edge scenario impact parquet.")
    parser.add_argument("--reference-nodes", default=None, help="Path to node reference labels parquet/csv.")
    parser.add_argument("--reference-edges", default=None, help="Path to edge reference labels parquet/csv.")
    parser.add_argument("--output-dir", default=None, help="Output directory override.")
    parser.add_argument("--threshold", type=float, default=None, help="Binary score threshold for F1/IoU metrics.")
    return parser.parse_args()


def _apply_cli_overrides(cfg: Model3Config, args: argparse.Namespace) -> Model3Config:
    updated = cfg
    if args.model1_nodes:
        updated = replace(updated, model1_nodes_input_candidates=(args.model1_nodes,), require_model1=True)
    if args.model1_edges:
        updated = replace(updated, model1_edges_input_candidates=(args.model1_edges,), require_model1=True)
    if args.model2_nodes:
        updated = replace(updated, model2_nodes_input_candidates=(args.model2_nodes,), require_model2=True)
    if args.model2_edges:
        updated = replace(updated, model2_edges_input_candidates=(args.model2_edges,))
    if args.reference_nodes:
        updated = replace(updated, reference_nodes_input_candidates=(args.reference_nodes,))
    if args.reference_edges:
        updated = replace(updated, reference_edges_input_candidates=(args.reference_edges,))
    if args.output_dir:
        updated = replace(updated, output_dir=args.output_dir)
    if args.threshold is not None:
        updated = replace(updated, classification_threshold=float(args.threshold))
    updated.validate()
    return updated


def main() -> None:
    args = _parse_args()
    cfg = _apply_cli_overrides(Model3Config(), args)
    result = run_validation_benchmark(cfg)
    print(f"[OK] {result.model_name}: outputs at {result.output_path}")


if __name__ == "__main__":
    main()

