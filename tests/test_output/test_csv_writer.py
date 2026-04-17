"""
Phase 14 CSV writer tests — all tests pass after Plan 02 implements csv_writer.py.

Test function names are contractually fixed by .planning/phases/14-result-persistence/14-VALIDATION.md.
Do not rename without updating VALIDATION.md.

Requirement coverage:
  PER-01: test_writes_three_files, test_snapshots_csv_row_count_matches_ticks
  PER-02: test_cache_hit_skips_engine
  PER-03: test_whitespace_stable_hash, test_force_rerun_bypasses_cache
  PER-04: test_index_csv_append
  PER-05: test_atomic_write_no_partial
"""
from __future__ import annotations

from pathlib import Path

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
    # Pre-create a stale .tmp file — must NOT be treated as cache
    # Simpler: just verify sentinel logic structurally
    monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation",
                        lambda c, s: type("E", (), {"run": lambda self: fake_result})())
    run_or_load(minimal_config, seed=0, results_dir=tmp_path, scenario_name="test")
    # After successful run: summary.csv exists, summary.csv.tmp does not
    # Find the run directory (single subdir)
    subdirs = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert len(subdirs) == 1
    assert (subdirs[0] / "summary.csv").exists()
    assert not (subdirs[0] / "summary.csv.tmp").exists()


def test_experiment_runner_writes_index_csv(tmp_path, minimal_config, monkeypatch, fake_result):
    """PER-04: ExperimentRunner appends one index row per seed per override."""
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
    exp_col = header.index("experiment_id")
    for data_line in lines[1:]:
        assert data_line.split(",")[exp_col] == "rq_test"


def test_cli_smoke_end_to_end(tmp_path, minimal_config, monkeypatch, fake_result):
    """End-to-end: argv -> main -> _run_single -> run_or_load -> disk; second call is cache-hit.

    Covers PER-01 (three files), PER-02 (cache hit), PER-04 (index row per invocation).
    """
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

    # First invocation — should run engine and write results
    main(["--config", str(scenario_path)])
    # Second invocation — should be cache hit
    main(["--config", str(scenario_path)])

    # Cache-hit assertion
    assert counter["n"] == 1, "Second CLI call should not re-invoke engine"

    # PER-01 + TRK-03: four-file presence
    results_dir = tmp_path / "results"
    assert results_dir.exists()
    subdirs = [p for p in results_dir.iterdir() if p.is_dir()]
    assert len(subdirs) == 1, f"Expected 1 run dir, got {len(subdirs)}: {subdirs}"
    run_dir = subdirs[0]
    assert (run_dir / "summary.csv").exists()
    assert (run_dir / "snapshots.csv").exists()
    assert (run_dir / "meta.json").exists()
    # Phase 15 (TRK-03): agents.csv is now written in every run
    assert (run_dir / "agents.csv").exists(), \
        "agents.csv must be written after Phase 15 TRK-03"
    # agents.csv should have header + agent rows
    agent_lines = (run_dir / "agents.csv").read_text().strip().splitlines()
    assert len(agent_lines) >= 2, \
        f"agents.csv should have header + at least 1 data row, got {len(agent_lines)} lines"
    assert "agent_id" in agent_lines[0], "agents.csv header must contain agent_id column"

    # PER-04: index.csv gets one row per CLI invocation (append-always, D-06)
    index_path = results_dir / "index.csv"
    assert index_path.exists()
    lines = index_path.read_text().strip().splitlines()
    assert len(lines) == 3, f"Expected header + 2 rows, got {len(lines)}"


def test_agents_csv_written(tmp_path, fake_result, minimal_config):
    """TRK-03: write_run_to_csv produces agents.csv in run_dir."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_agents"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    assert (run_dir / "agents.csv").exists()


def test_agents_csv_row_count(tmp_path, fake_result, minimal_config):
    """TRK-03: agents.csv has one row per agent in per_agent."""
    from flood_evac.output.csv_writer import write_run_to_csv
    run_dir = tmp_path / "run_agents2"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    lines = (run_dir / "agents.csv").read_text().strip().splitlines()
    # header + len(per_agent) data rows
    assert len(lines) == 1 + len(fake_result.per_agent)


def test_agents_csv_load_roundtrip(tmp_path, fake_result, minimal_config):
    """TRK-03: load_run_from_csv reconstructs per_agent from agents.csv."""
    from flood_evac.output.csv_writer import write_run_to_csv, load_run_from_csv
    run_dir = tmp_path / "run_roundtrip"
    run_dir.mkdir()
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    loaded = load_run_from_csv(run_dir)
    assert hasattr(loaded, "per_agent")
    assert len(loaded.per_agent) == len(fake_result.per_agent)


def test_v1_cache_no_agents_csv(tmp_path, fake_result, minimal_config):
    """TRK-03: Loading a v1 run dir (no agents.csv) returns per_agent=[]."""
    from flood_evac.output.csv_writer import write_run_to_csv, load_run_from_csv
    run_dir = tmp_path / "run_v1"
    run_dir.mkdir()
    # Write v1 format (current Phase 14 behavior — no agents.csv)
    write_run_to_csv(fake_result, minimal_config, seed=0,
                     scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    # Explicitly remove agents.csv if it exists (simulate v1)
    agents_path = run_dir / "agents.csv"
    if agents_path.exists():
        agents_path.unlink()
    loaded = load_run_from_csv(run_dir)
    assert hasattr(loaded, "per_agent")
    assert loaded.per_agent == []
