# Tests for ExperimentRunner and the build_simulation factory
import pytest
import networkx as nx

from flood_evac.config.models import (
    DemandConfig, DemandEntry, HazardConfig, NetworkConfig,
    RoutingConfig, ScenarioConfig, SimulationConfig,
)
from flood_evac.experiment import ExperimentResult, ExperimentRunner
from flood_evac.experiment.factory import build_simulation
from flood_evac.models.data import SimulationResult


# fixture

def make_minimal_scenario() -> ScenarioConfig:
    """Minimal ScenarioConfig for tests. Network paths point to fake files, factory must be patched."""
    # tests that run the engine must patch build_simulation
    return ScenarioConfig(
        network=NetworkConfig(
            edges_path="tests/fixtures/stub_edges.parquet",
            nodes_path="tests/fixtures/stub_nodes.parquet",
            exit_node_ids=[1],
        ),
        demand=DemandConfig(entries=[
            DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)
        ]),
        simulation=SimulationConfig(max_ticks=5),
    )


# tests

def test_experiment_result_dataclass():
    # ExperimentResult is a dataclass with expected fields
    result = ExperimentResult(
        experiment_id="rq1_baseline",
        num_runs=3,
        results=[],
        mean_clearance_time=None,
        mean_evacuated=0.0,
        mean_trapped=0.0,
        std_clearance_time=None,
        parameter_sets=[],
    )
    assert result.experiment_id == "rq1_baseline"
    assert result.num_runs == 3
    assert isinstance(result.results, list)


def test_run_all_returns_five_experiments(monkeypatch):
    # run_all() returns a dict with all 5 experiment keys

    def fake_run_experiment(self, experiment_id, overrides):
        return ExperimentResult(
            experiment_id=experiment_id,
            num_runs=len(overrides),
            results=[],
            mean_clearance_time=None,
            mean_evacuated=0.0,
            mean_trapped=0.0,
            std_clearance_time=None,
            parameter_sets=[o["params"] for o in overrides],
        )

    monkeypatch.setattr(ExperimentRunner, "run_experiment", fake_run_experiment)

    cfg = make_minimal_scenario()
    runner = ExperimentRunner(cfg, num_seeds=1)
    all_results = runner.run_all()

    expected_keys = {"rq1_baseline", "rq3_routing", "rq4_intervention", "rq5_behavior", "rq35_interaction"}
    assert set(all_results.keys()) == expected_keys
    for key, res in all_results.items():
        assert isinstance(res, ExperimentResult)
        assert res.experiment_id == key


def test_run_experiment_aggregates_over_seeds(monkeypatch, tmp_path):
    # run_experiment runs num_seeds times and returns aggregated metrics
    from flood_evac.models.data import SimulationResult

    class _FakeEngine:
        def run(self):
            return SimulationResult(
                snapshots=[],
                clearance_time=10,
                total_evacuated=1,
                total_trapped=0,
            )

    monkeypatch.setattr(
        "flood_evac.output.csv_writer.build_simulation",
        lambda config, seed: _FakeEngine(),
    )

    cfg = make_minimal_scenario()
    runner = ExperimentRunner(cfg, num_seeds=3, results_dir=tmp_path)
    overrides = [{"params": {}, "config_patch": {}}]
    result = runner.run_experiment("rq1_baseline", overrides)

    assert result.num_runs == 3  # 1 override × 3 seeds
    assert result.mean_evacuated == 1.0
    assert result.mean_trapped == 0.0
    assert result.mean_clearance_time == 10.0


def test_experiment_result_mean_clearance_none_when_no_clearance(monkeypatch, tmp_path):
    # mean_clearance_time is None when no runs had a clearance time
    from flood_evac.models.data import SimulationResult

    class _FakeEngine:
        def run(self):
            return SimulationResult(
                snapshots=[],
                clearance_time=None,
                total_evacuated=0,
                total_trapped=1,
            )

    monkeypatch.setattr(
        "flood_evac.output.csv_writer.build_simulation",
        lambda config, seed: _FakeEngine(),
    )

    cfg = make_minimal_scenario()
    runner = ExperimentRunner(cfg, num_seeds=2, results_dir=tmp_path)
    result = runner.run_experiment("rq4_intervention", [{"params": {}, "config_patch": {}}])

    assert result.mean_clearance_time is None
    assert result.std_clearance_time is None


def test_patch_config_produces_valid_scenario():
    # ExperimentRunner._patch_config correctly applies overrides
    cfg = make_minimal_scenario()
    runner = ExperimentRunner(cfg, num_seeds=1)
    patched = runner._patch_config({"routing": {"strategy": "adaptive"}})
    assert patched.routing.strategy == "adaptive"
    # Original unchanged
    assert cfg.routing.strategy == "static"
