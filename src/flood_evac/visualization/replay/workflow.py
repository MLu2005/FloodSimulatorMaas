from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from flood_evac.config.loader import ScenarioLoader
from flood_evac.models.data import SimulationResult
from flood_evac.visualization.export import export_visualization_bundle, make_run_output_dir
from flood_evac.visualization.replay.recorder import ReplayRecorder


@dataclass
class ReplayExportResult:
    scenario_id: str
    output_dir: Path
    artifact_paths: dict[str, Path]
    simulation_result: SimulationResult


def run_replay_export(
    config,
    *,
    scenario_id: str,
    output_root: str | Path = "outputs/replay",
) -> ReplayExportResult:
    from flood_evac.experiment.factory import build_simulation

    recorder = ReplayRecorder()
    engine = build_simulation(config, seed=config.seed, replay_recorder=recorder)
    result = engine.run()

    output_dir = make_run_output_dir(output_root)
    artifact_paths = export_visualization_bundle(
        canonical=engine.network_state._canonical,
        result=result,
        scenario_id=scenario_id,
        seed=config.seed,
        routing_policy=config.routing.strategy,
        total_demand=_total_demand(config),
        tick_duration_sec=config.simulation.tick_duration_sec,
        output_dir=output_dir,
        hazard_events=_flatten_hazard_schedule(engine.hazard_schedule),
        intervention_schedule=config.intervention_schedule,
        edge_state_frames=recorder.edge_state_frames,
        packet_state_frames=recorder.packet_state_frames,
        edge_id_by_key=recorder.edge_key_to_id,
    )

    return ReplayExportResult(
        scenario_id=scenario_id,
        output_dir=output_dir,
        artifact_paths=artifact_paths,
        simulation_result=result,
    )


def run_replay_export_from_scenario(
    scenario_path: str | Path,
    *,
    output_root: str | Path = "outputs/replay",
    project_root: Path | None = None,
) -> ReplayExportResult:
    scenario_path = Path(scenario_path)
    config = ScenarioLoader.load(scenario_path, project_root=project_root)
    return run_replay_export(
        config,
        scenario_id=scenario_path.stem,
        output_root=output_root,
    )


def _flatten_hazard_schedule(hazard_schedule) -> list:
    by_tick = getattr(hazard_schedule, "_by_tick", {})
    events = []
    for tick in sorted(by_tick):
        events.extend(by_tick[tick])
    return events


def _total_demand(config) -> int:
    return sum(entry.num_vehicles for entry in config.demand.entries)
