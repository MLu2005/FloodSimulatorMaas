from flood_evac.analysis import load


def test_discover_runs_finds_all(results_dir):
    runs = load.discover_runs(results_dir)
    assert len(runs) == 4
    assert all((r / "summary.csv").exists() for r in runs)


def test_discover_runs_is_recursive(tmp_path, make_run):
    # real suite nests runs under results/<suite>/<run>/ — must find them
    base = tmp_path / "results"
    make_run(
        base / "suite", scenario="rq1_static", seed=0, config_hash="aa00",
        clearance_time=200, total_evacuated=8, total_trapped=2,
        mean_travel_time=600.0,
    )
    runs = load.discover_runs(base)
    assert len(runs) == 1
    assert (runs[0] / "summary.csv").exists()


def test_collect_runs_merges_index_metadata(tmp_path, make_run, make_index):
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
    df = load.collect_runs(base)
    assert "variant" in df.columns
    assert "experiment_id" in df.columns
    assert df.loc[df["config_hash"] == "h0", "variant"].iloc[0] == "v_static"


def test_collect_runs_keeps_run_shared_across_experiments(tmp_path, make_run, make_index):
    # one physical run (identical config) can belong to two experiments via
    # two index rows with the same config_hash. Both memberships must survive.
    base = tmp_path / "results"
    make_run(
        base, scenario="s", seed=0, config_hash="shared",
        clearance_time=200, total_evacuated=8, total_trapped=2,
        mean_travel_time=600.0,
    )
    make_index(base, [
        {"scenario": "s", "experiment_id": "rq1", "variant": "rq1_v",
         "params_json": "{}", "seed": 0, "config_hash": "shared",
         "clearance_time": 200, "total_evacuated": 8, "total_trapped": 2},
        {"scenario": "s", "experiment_id": "rq2", "variant": "rq2_v",
         "params_json": "{}", "seed": 0, "config_hash": "shared",
         "clearance_time": 200, "total_evacuated": 8, "total_trapped": 2},
    ])
    df = load.collect_runs(base)
    assert set(df["experiment_id"]) == {"rq1", "rq2"}
    assert set(df["variant"]) == {"rq1_v", "rq2_v"}
    # filtering one experiment yields exactly one row for the run
    assert len(df[df["experiment_id"] == "rq2"]) == 1


def test_collect_runs_flags_censored_clearance(tmp_path, make_run):
    base = tmp_path / "results"
    make_run(
        base, scenario="s", seed=0, config_hash="done",
        clearance_time=200, total_evacuated=10, total_trapped=0,
        mean_travel_time=600.0,
    )
    make_run(
        base, scenario="s", seed=1, config_hash="cens",
        clearance_time=None, total_evacuated=8, total_trapped=0,
        mean_travel_time=600.0,
    )
    df = load.collect_runs(base)
    cleared = dict(zip(df["config_hash"], df["cleared"]))
    assert cleared["done"]
    assert not cleared["cens"]


def test_load_agents_has_status(results_dir):
    run = load.discover_runs(results_dir)[0]
    agents = load.load_agents(run)
    assert "status" in agents.columns
    assert set(agents["status"]) <= {"EVACUATED", "TRAPPED"}


def test_collect_runs_pulls_routing_from_meta(results_dir):
    df = load.collect_runs(results_dir)
    assert len(df) == 4
    assert set(df["routing_strategy"]) == {"static", "adaptive"}
    # numeric casting happened
    assert df["clearance_time"].dtype.kind in "if"
    assert df["clearance_time"].min() == 150


def test_collect_runs_severity_dug_from_nested_config(results_dir):
    df = load.collect_runs(results_dir)
    assert (df["severity_level"] == 0.2).all()
