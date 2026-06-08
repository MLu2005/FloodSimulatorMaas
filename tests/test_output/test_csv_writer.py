"""Tests for the CSV writer: writes files, uses cache to skip reruns, tracks runs in index.csv."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest


def test_writes_three_files(tmp_path: Path, fake_result, minimal_config):
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    assert (run_dir / "summary.csv").exists()
    assert (run_dir / "snapshots.csv").exists()
    assert (run_dir / "meta.json").exists()


def test_snapshots_csv_row_count_matches_ticks(tmp_path, fake_result, minimal_config):
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    text = (run_dir / "snapshots.csv").read_text().strip().splitlines()
    # 1 header + 2 data rows (fake_result has 2 snapshots)
    assert len(text) == 3


def test_cache_hit_skips_engine(tmp_path, minimal_config, monkeypatch, fake_result):
    from flood_evac.output.csv_writer import run_or_load
    counter = {"n": 0}

    class _FakeEngine:
        def run(self):
            counter["n"] += 1
            return fake_result

    def _fake_build(config, seed):
        return _FakeEngine()

    monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", _fake_build)
    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test")
    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test")
    assert counter["n"] == 1


def test_whitespace_stable_hash(minimal_config):
    from flood_evac.output.csv_writer import compute_cache_key
    h1 = compute_cache_key(minimal_config, seed=0)
    h2 = compute_cache_key(minimal_config, seed=0)
    assert h1 == h2
    assert len(h1) == 8  # sha256[:8]


def test_force_rerun_bypasses_cache(tmp_path, minimal_config, monkeypatch, fake_result):
    from flood_evac.output.csv_writer import run_or_load
    counter = {"n": 0}

    class _FakeEngine:
        def run(self):
            counter["n"] += 1
            return fake_result

    monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation",
                        lambda c, s: _FakeEngine())
    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test")
    run_or_load(minimal_config, seed=0, results_dir=tmp_path,
                scenario_name="test", force=True)
    assert counter["n"] == 2


def test_index_csv_append(tmp_path):
    from flood_evac.output.csv_writer import append_index_row
    row = {
        "scenario": "test", "experiment_id": "single", "seed": 0,
        "config_hash": "abc12345", "clearance_time": 10,
        "total_evacuated": 7, "total_trapped": 1,
    }
    append_index_row(tmp_path, row)
    append_index_row(tmp_path, {**row, "seed": 1})
    append_index_row(tmp_path, {**row, "seed": 2})
    lines = (tmp_path / "index.csv").read_text().strip().splitlines()
    assert len(lines) == 4  # 1 header + 3 data rows


def test_atomic_write_no_partial(tmp_path, minimal_config, monkeypatch, fake_result):
    from flood_evac.output.csv_writer import run_or_load
    monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation",
                        lambda c, s: type("E", (), {"run": lambda self: fake_result})())
    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test")
    # after a run: summary.csv must exist, no leftover .tmp file
    # find the run folder (only one subdir)
    subdirs = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert len(subdirs) == 1
    assert (subdirs[0] / "summary.csv").exists()
    assert not (subdirs[0] / "summary.csv.tmp").exists()


def test_experiment_runner_writes_index_csv(tmp_path, minimal_config, monkeypatch, fake_result):
    """ExperimentRunner appends one index row per seed per override."""
    from flood_evac.experiment.runner import ExperimentRunner

    class _FakeEngine:
        def run(self):
            return fake_result

    monkeypatch.setattr(
        "flood_evac.output.csv_writer.build_simulation",
        lambda config, seed: _FakeEngine(),
    )

    runner = ExperimentRunner(
        minimal_config,
        num_seeds=2,
        scenario_name="test",
        results_dir=tmp_path,
    )
    runner.run_experiment("rq_test", [{"params": {}, "config_patch": {}}])

    index_path = tmp_path / "index.csv"
    assert index_path.exists()
    lines = index_path.read_text().strip().splitlines()
    # 1 header + 2 data rows (num_seeds=2, one override)
    assert len(lines) == 3
    header = lines[0].split(",")
    assert "experiment_id" in header
    assert "variant" in header
    assert "params_json" in header
    exp_col = header.index("experiment_id")
    for data_line in lines[1:]:
        assert data_line.split(",")[exp_col] == "rq_test"


def test_cli_smoke_end_to_end(tmp_path, minimal_config, monkeypatch, fake_result):
    """Full run from CLI args to disk using the simple single-run CLI path."""
    import yaml
    from flood_evac.__main__ import main

    # Write the minimal_config to a scenario YAML that ScenarioLoader can load
    scenario_dict = minimal_config.model_dump()
    scenario_path = tmp_path / "smoke_scenario.yaml"
    scenario_path.write_text(yaml.safe_dump(scenario_dict))

    # Run the CLI from inside tmp_path so Path("results") resolves there
    monkeypatch.chdir(tmp_path)

    counter = {"n": 0}

    class _FakeEngine:
        def run(self):
            counter["n"] += 1
            return fake_result

    monkeypatch.setattr(
        "flood_evac.output.csv_writer.build_simulation",
        lambda config, seed: _FakeEngine(),
    )

    # Each invocation runs the engine and rewrites the scenario result directory.
    main(["--config", str(scenario_path), "--force-rerun"])
    main(["--config", str(scenario_path), "--force-rerun"])

    assert counter["n"] == 2

    # Verify all four output files were written
    results_dir = tmp_path / "results"
    assert results_dir.exists()
    subdirs = [p for p in results_dir.iterdir() if p.is_dir()]
    assert len(subdirs) == 1, f"Expected 1 run dir, got {len(subdirs)}: {subdirs}"
    run_dir = subdirs[0]
    assert (run_dir / "summary.csv").exists()
    assert (run_dir / "snapshots.csv").exists()
    assert (run_dir / "meta.json").exists()
    # agents.csv is written alongside the other files
    assert (run_dir / "agents.csv").exists(), "agents.csv must be written for every run"
    agent_lines = (run_dir / "agents.csv").read_text().strip().splitlines()
    assert len(agent_lines) >= 2, \
        f"agents.csv should have header + at least 1 data row, got {len(agent_lines)} lines"
    assert "agent_id" in agent_lines[0], "agents.csv header must contain agent_id column"



def test_agents_csv_written(tmp_path, fake_result, minimal_config):
    """write_run_to_csv produces agents.csv in run_dir."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_agents"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    assert (run_dir / "agents.csv").exists()


def test_agents_csv_row_count(tmp_path, fake_result, minimal_config):
    """agents.csv has one row per agent in per_agent."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_agents2"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    lines = (run_dir / "agents.csv").read_text().strip().splitlines()
    # header + len(per_agent) data rows
    assert len(lines) == 1 + len(fake_result.per_agent)


def test_agents_csv_contains_behavior_columns(tmp_path, fake_result, minimal_config):
    """agents.csv includes behavior fields needed for validation analysis."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_agent_behavior"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    header = (run_dir / "agents.csv").read_text().splitlines()[0].split(",")
    assert "compliance_rate" in header
    assert "departure_delay" in header
    assert "vehicle_type" in header
    assert "household_size" in header
    assert "known_exit_count" in header
    assert "actual_exit_node" in header
    assert "reroute_count" in header
    assert "route_discovery_mode" in header
    assert "route_failure_count" in header


def test_agents_csv_load_roundtrip(tmp_path, fake_result, minimal_config):
    """load_run_from_csv reconstructs per_agent from agents.csv."""
    from flood_evac.output.csv_writer import write_run_to_csv, load_run_from_csv
    run_dir = tmp_path / "run_roundtrip"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    loaded = load_run_from_csv(run_dir)
    assert hasattr(loaded, "per_agent")
    assert len(loaded.per_agent) == len(fake_result.per_agent)


def test_v1_cache_no_agents_csv(tmp_path, fake_result, minimal_config):
    """Loading a run dir without agents.csv (older format) returns per_agent=[]."""
    from flood_evac.output.csv_writer import write_run_to_csv, load_run_from_csv
    run_dir = tmp_path / "run_v1"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    # Remove agents.csv to simulate an older run that predates per-agent tracking
    agents_path = run_dir / "agents.csv"
    if agents_path.exists():
        agents_path.unlink()
    loaded = load_run_from_csv(run_dir)
    assert hasattr(loaded, "per_agent")
    assert loaded.per_agent == []


def test_summary_csv_has_config_columns(tmp_path, fake_result, minimal_config):
    """summary.csv includes routing_strategy, compliance_rate, information_access, local_knowledge_baseline."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_cols"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    header = (run_dir / "summary.csv").read_text().splitlines()[0].split(",")
    assert "routing_strategy" in header
    assert "compliance_rate" in header
    assert "information_access" in header
    assert "local_knowledge_baseline" in header


def test_index_csv_has_config_columns(tmp_path):
    """index.csv includes routing_strategy, compliance_rate, information_access, local_knowledge_baseline."""
    from flood_evac.output.csv_writer import append_index_row
    row = {
        "scenario": "test", "experiment_id": "e1", "seed": 0,
        "config_hash": "abc", "clearance_time": 10,
        "total_evacuated": 7, "total_trapped": 1,
        "routing_strategy": "adaptive", "compliance_rate": 0.8,
        "information_access": 0.6, "local_knowledge_baseline": 0.3,
    }
    append_index_row(tmp_path, row)
    header = (tmp_path / "index.csv").read_text().splitlines()[0].split(",")
    assert "routing_strategy" in header
    assert "compliance_rate" in header
    assert "information_access" in header
    assert "local_knowledge_baseline" in header


def test_run_or_load_skips_godot_outputs_when_disabled(tmp_path, minimal_config, monkeypatch, fake_result):
    from flood_evac.config.models import OutputConfig
    from flood_evac.output.csv_writer import run_or_load

    class _FakeEngine:
        output_config = OutputConfig(write_godot=False)
        godot_frames = [{"tick": 0, "agents": [], "ambulances": []}]
        network_state = SimpleNamespace(_canonical=SimpleNamespace(graph=SimpleNamespace()))

        def run(self):
            return fake_result

    monkeypatch.setattr(
        "flood_evac.output.csv_writer.build_simulation",
        lambda config, seed: _FakeEngine(),
    )

    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test", force=True)
    run_dir = next(path for path in tmp_path.iterdir() if path.is_dir())

    assert not (run_dir / "network_godot.json").exists()
    assert not (run_dir / "agent_positions_godot.json").exists()
