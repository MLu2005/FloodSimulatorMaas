"""
Grid Sweep Runner for Flood Evacuation Simulations

Generates all combinations of demand × hazard × routing × behavior scenarios
and runs each with multiple stochastic seeds.

Usage:
    python -m flood_evac.experiment.grid_sweep --num-seeds 20
"""
from __future__ import annotations

import argparse
import itertools
import shutil
from pathlib import Path

import yaml


def get_project_root() -> Path:
    """Find the project root (directory containing pyproject.toml)."""
    cwd = Path.cwd()
    for directory in [cwd, *cwd.parents]:
        if (directory / "pyproject.toml").exists():
            return directory
    # Fallback to cwd if not found
    return cwd


def load_yaml(path: Path) -> dict:
    """Load and return parsed YAML file."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def extract_variations(folder: Path) -> list[tuple[str, Path]]:
    """Extract all variation configs from a folder."""
    variations = []
    if not folder.exists():
        return variations
    for yaml_file in sorted(folder.glob("*.yaml")):
        name = yaml_file.stem
        for prefix in ["demand_", "hazard_s", "routing_", "behavior_"]:
            if name.startswith(prefix):
                name = name[len(prefix):]
        variations.append((name, yaml_file))
    return variations


def generate_grid_scenarios(
    scenarios_dir: Path | None = None,
    output_dir: Path | None = None,
) -> list[Path]:
    """
    Generate all scenario YAML files for the grid sweep.
    
    Returns:
        List of paths to generated scenario YAML files
    """
    project_root = get_project_root()
    
    if scenarios_dir is None:
        scenarios_dir = project_root / "scenarios"
    
    if output_dir is None:
        output_dir = project_root / "results" / "grid_scenarios"
    
    demand_folder = scenarios_dir / "04_demand"
    hazard_folder = scenarios_dir / "01_hazard_severity"
    routing_folder = scenarios_dir / "02_routing"
    behavior_folder = scenarios_dir / "03_behavior"

    demands = extract_variations(demand_folder)
    hazards = extract_variations(hazard_folder)
    routings = extract_variations(routing_folder)
    behaviors = extract_variations(behavior_folder)

    print(f"Found variations:")
    print(f"  Demand: {len(demands)} ({[d[0] for d in demands]})")
    print(f"  Hazard: {len(hazards)} ({[h[0] for h in hazards]})")
    print(f"  Routing: {len(routings)} ({[r[0] for r in routings]})")
    print(f"  Behavior: {len(behaviors)} ({[b[0] for b in behaviors]})")

    # Clean and create output directory
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generated_files = []

    # Cross-product of all variations
    for idx, ((d_name, d_path), (h_name, h_path), (r_name, r_path), (b_name, b_path)) in enumerate(
        itertools.product(demands, hazards, routings, behaviors)
    ):
        combo_name = f"grid_{idx:03d}_{d_name}_h{h_name}_r{r_name}_b{b_name}"

        # Start with demand config as base
        merged = load_yaml(d_path)

        # Merge hazard settings
        if h_name != "no_hazard":
            hazard_config = load_yaml(h_path)
            if "hazard" in hazard_config:
                merged["hazard"] = hazard_config["hazard"]

        # Merge routing settings
        if r_name != "static":
            routing_config = load_yaml(r_path)
            if "routing" in routing_config:
                merged["routing"] = routing_config["routing"]

        # Merge behavior settings
        if b_name != "full_compliance":
            behavior_config = load_yaml(b_path)
            if "behavior" in behavior_config:
                merged["behavior"] = behavior_config["behavior"]

        # Write scenario file
        output_path = output_dir / f"{combo_name}.yaml"
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(merged, f)
        generated_files.append(output_path)

    print(f"Generated {len(generated_files)} scenario files in {output_dir}")
    return generated_files


def run_grid_sweep(
    *,
    num_seeds: int = 20,
    scenarios_dir: Path | None = None,
) -> None:
    """Run the grid sweep using parallel_runner."""
    project_root = get_project_root()
    
    # Generate all scenario files
    scenario_files = generate_grid_scenarios(scenarios_dir)
    
    total_runs = len(scenario_files) * num_seeds
    print(f"\nTotal runs: {len(scenario_files)} scenarios × {num_seeds} seeds = {total_runs}")

    # Build the parallel_runner command
    import subprocess
    
    results_dir = project_root / "results" / "grid_sweep"
    
    cmd = [
        sys.executable, "-m", "flood_evac.experiment.parallel_runner",
        "--num-seeds", str(num_seeds),
        "--results-dir", str(results_dir),
    ]
    
    print(f"\nRunning {len(scenario_files)} scenarios × {num_seeds} seeds = {total_runs} total runs...")
    print()
    
    # Run parallel_runner with all scenario files
    result = subprocess.run(
        cmd + [str(p) for p in sorted(scenario_files)],
        cwd=project_root,
    )
    
    if result.returncode != 0:
        print(f"Warning: parallel_runner exited with code {result.returncode}")
    else:
        print("\nGrid sweep completed!")
        ok_count = 0
        failed_count = 0
        
        # Count results from summary file
        summary_path = project_root / "results" / "grid_sweep" / "scenario_runs_summary.csv"
        if summary_path.exists():
            with open(summary_path, "r") as f:
                lines = f.readlines()
                if len(lines) > 1:
                    ok_count = sum(1 for line in lines[1:] if ",ok," in line)
                    failed_count = sum(1 for line in lines[1:] if ",failed," in line)
            
            print(f"Completed {ok_count} runs, failed {failed_count}")
            print(f"Summary saved: {summary_path}")


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for grid sweep runner."""
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.experiment.grid_sweep",
        description="Run grid sweep across all demand × hazard × routing × behavior combinations.",
    )
    parser.add_argument(
        "--num-seeds",
        type=int,
        default=20,
        help="Number of stochastic seeds per combination (default: 20)",
    )
    parser.add_argument(
        "--scenarios-dir",
        type=str,
        default=None,
        help="Directory containing scenario YAML files (default: auto-detect)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate scenario files but don't run simulations",
    )

    args = parser.parse_args(argv)

    scenarios_dir = Path(args.scenarios_dir) if args.scenarios_dir else None
    
    scenario_files = generate_grid_scenarios(scenarios_dir)
    
    if args.dry_run:
        print(f"\nDry run: generated {len(scenario_files)} scenario files")
        print("Run without --dry-run to execute simulations")
    else:
        run_grid_sweep(
            num_seeds=args.num_seeds,
            scenarios_dir=scenarios_dir,
        )


if __name__ == "__main__":
    import sys
    main()