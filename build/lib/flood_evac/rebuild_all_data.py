from pathlib import Path
import subprocess
import sys


def run_step(script_name: str) -> None:
    project_root = Path(__file__).resolve().parents[2]
    script_path = project_root / "src" / "flood_evac" / script_name

    if not script_path.exists():
        raise FileNotFoundError(f"Missing script: {script_path}")

    print()
    print("=" * 80)
    print(f"[RUN] {script_name}")
    print("=" * 80)

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(project_root),
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(f"Step failed: {script_name} (exit code {result.returncode})")


def main() -> None:
    steps = [
        "detect_road_water_crossings.py",
        "detect_topological_intersections.py",
        "sync_authoritative_core.py",
        "rebuild_clean_final_core.py",
        "qa_check_data_consistency.py",
    ]

    for step in steps:
        run_step(step)

    print()
    print("[DONE] Full rebuild pipeline completed successfully.")


if __name__ == "__main__":
    main()