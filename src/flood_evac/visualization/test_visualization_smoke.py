from pathlib import Path

from src.flood_evac.models.data import SimulationResult, TickSnapshot
from src.flood_evac.visualization.export import (
    export_result_bundle,
    make_run_output_dir,
)
from src.flood_evac.visualization.plots import render_evacuation_curve


def main() -> None:
    out_dir = make_run_output_dir()

    result = SimulationResult(
        snapshots=[
            TickSnapshot(tick=0, waiting=0, at_node=0, in_transit=800, in_queue=200, evacuated=0, trapped=0),
            TickSnapshot(tick=1, waiting=0, at_node=30, in_transit=700, in_queue=220, evacuated=30, trapped=0),
            TickSnapshot(tick=2, waiting=0, at_node=40, in_transit=600, in_queue=240, evacuated=60, trapped=0),
            TickSnapshot(tick=3, waiting=0, at_node=30, in_transit=500, in_queue=210, evacuated=140, trapped=5),
            TickSnapshot(tick=4, waiting=0, at_node=20, in_transit=420, in_queue=180, evacuated=260, trapped=10),
            TickSnapshot(tick=5, waiting=0, at_node=10, in_transit=300, in_queue=140, evacuated=430, trapped=20),
            TickSnapshot(tick=6, waiting=0, at_node=5, in_transit=180, in_queue=90, evacuated=620, trapped=25),
            TickSnapshot(tick=7, waiting=0, at_node=0, in_transit=80, in_queue=40, evacuated=770, trapped=30),
            TickSnapshot(tick=8, waiting=0, at_node=0, in_transit=10, in_queue=5, evacuated=940, trapped=35),
            TickSnapshot(tick=9, waiting=0, at_node=0, in_transit=0, in_queue=0, evacuated=960, trapped=40),
        ],
        clearance_time=9,
        total_evacuated=960,
        total_trapped=40,
        mean_travel_time=1200.0,
        bottleneck_edges=[101, 102, 103],
        agent_exposure={},
    )

    _, tick_csv = export_result_bundle(
        result,
        scenario_id="maastricht_baseline",
        seed=42,
        routing_policy="static",
        total_demand=1000,
        tick_duration_sec=60.0,
        output_dir=out_dir,
    )

    figure_path = render_evacuation_curve(
        tick_csv,
        Path(out_dir) / "figures" / "evacuation_curve.png",
        )

    print(f"[OK] output dir: {out_dir}")
    print(f"[OK] figure: {figure_path}")


if __name__ == "__main__":
    main()