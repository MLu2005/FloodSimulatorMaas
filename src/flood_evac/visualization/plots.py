from __future__ import annotations

import csv
from pathlib import Path

import matplotlib.pyplot as plt


def render_evacuation_curve(tick_series_csv: str | Path, output_png: str | Path) -> Path:
    """
    Read tick_series.csv and create a simple evacuation curve plot.
    """
    tick_series_csv = Path(tick_series_csv)
    output_png = Path(output_png)

    times = []
    evacuated = []
    trapped = []
    in_queue = []

    with tick_series_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            times.append(float(row["sim_time_s"]))
            evacuated.append(int(row["evacuated"]))
            trapped.append(int(row["trapped"]))
            in_queue.append(int(row["in_queue"]))

    plt.figure(figsize=(10, 6))
    plt.plot(times, evacuated, label="Evacuated")
    plt.plot(times, trapped, label="Trapped")
    plt.plot(times, in_queue, label="In Queue")
    plt.xlabel("Simulation time (s)")
    plt.ylabel("Count")
    plt.title("Evacuation curve")
    plt.legend()
    plt.tight_layout()

    output_png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_png, dpi=150)
    plt.close()

    return output_png