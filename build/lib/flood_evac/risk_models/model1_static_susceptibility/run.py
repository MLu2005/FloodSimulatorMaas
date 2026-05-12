from __future__ import annotations

import argparse

from flood_evac.risk_models.model1_static_susceptibility.config import Model1Config
from flood_evac.risk_models.model1_static_susceptibility.model import run_static_susceptibility


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Model 1 static terrain-based flood susceptibility.")
    parser.add_argument("--output-dir", default=None, help="Optional output directory override.")
    parser.add_argument(
        "--classification-method",
        choices=["quantile", "fixed", "jenks"],
        default=None,
        help="Classification method for susceptibility classes.",
    )
    parser.add_argument(
        "--neighborhood-mode",
        choices=["graph", "spatial"],
        default=None,
        help="Neighborhood mode for local topographic features.",
    )
    parser.add_argument(
        "--export-geojson",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable or disable GeoJSON outputs.",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    cfg = Model1Config(
        output_dir=args.output_dir or Model1Config().output_dir,
        classification_method=args.classification_method or Model1Config().classification_method,
        neighborhood_mode=args.neighborhood_mode or Model1Config().neighborhood_mode,
        export_geojson=Model1Config().export_geojson if args.export_geojson is None else bool(args.export_geojson),
    )
    result = run_static_susceptibility(cfg)
    print(f"[OK] {result.model_name}: processed {result.num_edges} edges, outputs at {result.output_path}")


if __name__ == "__main__":
    main()
