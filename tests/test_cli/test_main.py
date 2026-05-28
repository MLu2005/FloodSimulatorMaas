# Tests for the flood_evac CLI entry point
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml


def write_minimal_scenario(tmp_path: Path) -> Path:
    # write a minimal scenario YAML file
    scenario = {
        "network": {
            "edges_path": "data/core/edges.parquet",
            "nodes_path": "data/core/nodes.parquet",
            "exit_node_ids": [1],
        },
        "demand": {
            "entries": [{"origin_node_id": 0, "num_vehicles": 1, "departure_tick": 0}]
        },
    }
    path = tmp_path / "scenario.yaml"
    path.write_text(yaml.dump(scenario))
    return path


def write_minimal_experiment(tmp_path: Path, scenario_path: Path) -> Path:
    # write an experiment YAML that points to a scenario file
    experiment = {
        "scenario": str(scenario_path),
        "num_seeds": 1,
        "experiments": [
            {
                "id": "rq3_routing",
                "overrides": [
                    {
                        "params": {"routing": "static"},
                        "config_patch": {"routing": {"strategy": "static"}},
                    }
                ],
            }
        ],
    }
    path = tmp_path / "experiment.yaml"
    path.write_text(yaml.dump(experiment))
    return path


def test_missing_flags_exits_nonzero(tmp_path):
    # running without --config or --experiment should exit with a non-zero code
    from flood_evac.__main__ import main

    with pytest.raises(SystemExit) as exc_info:
        main(argv=[])
    assert exc_info.value.code != 0


def test_config_flag_dispatches_to_run_single(tmp_path):
    # --config flag calls _run_single with the given path
    scenario = write_minimal_scenario(tmp_path)

    with patch("flood_evac.__main__._run_single") as mock_run:
        from flood_evac.__main__ import main

        main(argv=["--config", str(scenario)])
        mock_run.assert_called_once_with(str(scenario), force=False, results_dir="results")


def test_experiment_flag_dispatches_to_run_experiment(tmp_path):
    # --experiment flag calls _run_experiment with the given path
    scenario = write_minimal_scenario(tmp_path)
    experiment = write_minimal_experiment(tmp_path, scenario)

    with patch("flood_evac.__main__._run_experiment") as mock_run:
        from flood_evac.__main__ import main

        main(argv=["--experiment", str(experiment)])
        mock_run.assert_called_once_with(str(experiment), force=False, workers=1, results_dir="results")


def test_experiment_workers_flag_dispatches_to_run_experiment(tmp_path):
    scenario = write_minimal_scenario(tmp_path)
    experiment = write_minimal_experiment(tmp_path, scenario)

    with patch("flood_evac.__main__._run_experiment") as mock_run:
        from flood_evac.__main__ import main

        main(argv=["--experiment", str(experiment), "--workers", "4"])
        mock_run.assert_called_once_with(str(experiment), force=False, workers=4, results_dir="results")


def test_experiment_results_dir_flag_dispatches_to_run_experiment(tmp_path):
    scenario = write_minimal_scenario(tmp_path)
    experiment = write_minimal_experiment(tmp_path, scenario)

    with patch("flood_evac.__main__._run_experiment") as mock_run:
        from flood_evac.__main__ import main

        main(argv=["--experiment", str(experiment), "--results-dir", "results/debug"])
        mock_run.assert_called_once_with(
            str(experiment),
            force=False,
            workers=1,
            results_dir="results/debug",
        )


def test_experiment_config_validates_minimal_yaml(tmp_path):
    # ExperimentConfig accepts a valid experiment YAML
    from flood_evac.config.experiment import ExperimentConfig

    data = {
        "scenario": "scenarios/base.yaml",
        "num_seeds": 3,
        "experiments": [
            {
                "id": "rq3_routing",
                "overrides": [
                    {
                        "params": {"routing": "static"},
                        "config_patch": {"routing": {"strategy": "static"}},
                    }
                ],
            }
        ],
    }
    cfg = ExperimentConfig.model_validate(data)
    assert cfg.num_seeds == 3
    assert cfg.experiments[0].id == "rq3_routing"
    assert len(cfg.experiments[0].overrides) == 1


def test_main_module_has_docstring():
    # __main__ module has a module-level docstring
    import flood_evac.__main__ as module

    assert module.__doc__ is not None and len(module.__doc__.strip()) > 0
