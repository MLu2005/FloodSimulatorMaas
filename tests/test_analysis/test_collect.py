"""Tests for load.collect_agents and load.collect_snapshots."""
from flood_evac.analysis import load


def test_collect_agents_stacks_all_runs(results_dir):
    df = load.collect_agents(results_dir)
    # 4 runs x 2 agents each = 8 rows
    assert len(df) == 8
    assert "seed" in df.columns
    assert "routing_strategy" in df.columns
    assert "agent_id" in df.columns
    assert "status" in df.columns


def test_collect_agents_tags_variant_from_index(tmp_path, make_run, make_index):
    base = tmp_path / "results"
    make_run(
        base, scenario="s", seed=0, config_hash="h0",
        clearance_time=200, total_evacuated=8, total_trapped=2,
        mean_travel_time=600.0, routing_strategy="static",
    )
    make_index(base, [
        {"scenario": "s", "experiment_id": "exp1", "variant": "v_static",
         "params_json": "{}", "seed": 0, "config_hash": "h0",
         "clearance_time": 200, "total_evacuated": 8, "total_trapped": 2},
    ])
    df = load.collect_agents(base)
    assert "variant" in df.columns
    assert (df["variant"] == "v_static").all()


def test_collect_snapshots_stacks_all_runs(results_dir):
    df = load.collect_snapshots(results_dir)
    # 4 runs x 2 ticks each = 8 rows
    assert len(df) == 8
    assert "seed" in df.columns
    assert "routing_strategy" in df.columns
    assert "tick" in df.columns
    assert "evacuated" in df.columns


def test_collect_snapshots_tags_variant_from_index(tmp_path, make_run, make_index):
    base = tmp_path / "results"
    make_run(
        base, scenario="s", seed=0, config_hash="h0",
        clearance_time=150, total_evacuated=9, total_trapped=1,
        mean_travel_time=500.0, routing_strategy="adaptive",
    )
    make_index(base, [
        {"scenario": "s", "experiment_id": "exp1", "variant": "v_adaptive",
         "params_json": "{}", "seed": 0, "config_hash": "h0",
         "clearance_time": 150, "total_evacuated": 9, "total_trapped": 1},
    ])
    df = load.collect_snapshots(base)
    assert "variant" in df.columns
    assert (df["variant"] == "v_adaptive").all()
