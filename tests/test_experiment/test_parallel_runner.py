import csv
import textwrap

from flood_evac.experiment.parallel_runner import build_jobs, run_scenarios
from flood_evac.models.data import SimulationResult, TickSnapshot


def _write_scenario(path):
    path.write_text(textwrap.dedent("""\
        version: 1
        network:
          edges_path: "fake_edges.parquet"
          nodes_path: "fake_nodes.parquet"
          exit_node_ids: [1]
        demand:
          entries:
            - origin_node_id: 0
              num_vehicles: 1
              departure_tick: 0
    """))


def test_build_jobs_expands_scenarios_and_seeds(tmp_path):
    jobs = build_jobs([tmp_path / "a.yaml", tmp_path / "b.yaml"], num_seeds=3)

    assert len(jobs) == 6
    assert [job.seed for job in jobs[:3]] == [0, 1, 2]
    assert jobs[0].scenario_name == "a"
    assert jobs[3].scenario_name == "b"


def test_run_scenarios_serial_writes_summary(monkeypatch, tmp_path):
    scenario_path = tmp_path / "baseline.yaml"
    _write_scenario(scenario_path)
    calls = []

    def fake_run_or_load(config, seed, results_dir, scenario_name, force=False):
        calls.append((seed, scenario_name, force))
        return SimulationResult(
            snapshots=[TickSnapshot(0, 0, 0, 0, 0, 1, 0)],
            clearance_time=7,
            total_evacuated=1,
            total_trapped=0,
            mean_travel_time=35.0,
        )

    monkeypatch.setattr(
        "flood_evac.experiment.parallel_runner.run_scenario_or_load",
        fake_run_or_load,
    )

    results_dir = tmp_path / "results"
    rows = run_scenarios(
        [scenario_path],
        num_seeds=2,
        max_workers=1,
        results_dir=results_dir,
        force=True,
    )

    assert [(row.seed, row.status) for row in rows] == [(0, "ok"), (1, "ok")]
    assert calls == [(0, "baseline", True), (1, "baseline", True)]

    with open(results_dir / "scenario_runs_summary.csv", newline="", encoding="utf-8") as handle:
        summary_rows = list(csv.DictReader(handle))
    assert len(summary_rows) == 2
    assert summary_rows[0]["scenario"] == "baseline"
    assert summary_rows[0]["total_evacuated"] == "1"


def test_run_scenarios_captures_failures(monkeypatch, tmp_path):
    scenario_path = tmp_path / "bad.yaml"
    _write_scenario(scenario_path)

    def fake_run_or_load(config, seed, results_dir, scenario_name, force=False):
        raise RuntimeError("boom")

    monkeypatch.setattr(
        "flood_evac.experiment.parallel_runner.run_scenario_or_load",
        fake_run_or_load,
    )

    rows = run_scenarios(
        [scenario_path],
        num_seeds=1,
        max_workers=1,
        results_dir=tmp_path / "results",
    )

    assert len(rows) == 1
    assert rows[0].status == "failed"
    assert "RuntimeError: boom" in rows[0].error
