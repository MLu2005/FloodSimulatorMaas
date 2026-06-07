# Written by Kristupas
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
EXPERIMENT_PATH = Path(__file__).with_name("experiment.yaml")
GENERATED_DIR = Path(__file__).with_name("_generated")
EXIT_NODES_PATH = ROOT / "data/exit_nodes/exit_nodes_table.md"

DEFAULTS = {
    "agents": 1500,
    "max_ticks": 1800,
    "departure_delay_max_ticks": 120,
    "reroute_interval": 10,
    "route_discovery_mode": "fallback_full_graph",
    "route_discovery_delay_ticks": 0,
    "hazard_max_events": 240,
    "hazard_severity": 0.16,
    "congestion_weight": 1.0,
    "compliance_rate": 1.0,
    "rerouting_willingness": 1.0,
    "results_dir": "results/information_routing_agents1500_v7",
}


def expected_runs(path: Path) -> int:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    seeds = int(data.get("num_seeds", 1))

    overrides = 0
    for item in data.get("experiments", []):
        overrides += len(item.get("overrides", []))

    return seeds * overrides


def exit_node_ids() -> list[int]:
    ids = []

    # the first column in this markdown table is the osmnx node id
    for line in EXIT_NODES_PATH.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue

        cells = []
        for cell in line.strip("|").split("|"):
            cells.append(cell.strip())

        if not cells:
            continue
        value = cells[0]
        if value.isdigit():
            ids.append(int(value))
    if not ids:
        raise RuntimeError(f"No exit node IDs found in {EXIT_NODES_PATH}")
    return ids


def usable_exit_node_ids(base_scenario: dict) -> list[int]:
    from flood_evac.network.loader import CanonicalNetwork

    # some hand-picked exits are not reachable in the directed road graph
    network = base_scenario["network"]
    canonical = CanonicalNetwork(
        nodes_path=ROOT / network["nodes_path"],
        edges_path=ROOT / network["edges_path"],
    )
    ids = exit_node_ids()

    usable = []
    skipped = []
    graph_nodes = canonical.graph.nodes()
    for node_id in ids:
        node_exists = node_id in graph_nodes
        has_incoming_road = node_exists and canonical.graph.in_degree(node_id) > 0
        if has_incoming_road:
            usable.append(node_id)
        else:
            skipped.append(node_id)

    if skipped:
        print(
            f"[setup] skipped unreachable/missing exit nodes: {skipped}",
            file=sys.stderr,
            flush=True,
        )
    if not usable:
        raise RuntimeError("No usable exit nodes found")
    return usable


def set_generated_agents(base_scenario: dict, num_agents: int) -> None:
    generated = base_scenario["demand"]["generated"]
    if isinstance(generated, list):
        generated[0]["num_agents"] = num_agents
    else:
        generated["num_agents"] = num_agents


def generated_experiment_path(
    num_agents: int,
    max_ticks: int,
    departure_delay_max_ticks: int,
    reroute_interval: int,
    route_discovery_mode: str,
    route_discovery_delay_ticks: int,
    hazard_max_events: int,
    hazard_severity: float,
    congestion_weight: float,
    compliance_rate: float,
    rerouting_willingness: float,
) -> Path:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    experiment = yaml.safe_load(EXPERIMENT_PATH.read_text(encoding="utf-8"))

    # keep the source yaml stable; write local run settings into generated yaml
    for entry in experiment.get("experiments", []):
        for override in entry.get("overrides", []):
            patch = override.setdefault("config_patch", {})
            routing_patch = patch.setdefault("routing", {})
            routing_patch["reroute_interval"] = reroute_interval
            routing_patch["congestion_weight"] = congestion_weight
            behavior_patch = patch.setdefault("behavior", {})
            behavior_patch["route_discovery_mode"] = route_discovery_mode
            behavior_patch["route_discovery_delay_ticks_baseline"] = route_discovery_delay_ticks
            stochastic_patch = patch.setdefault("hazard", {}).setdefault("stochastic", {})
            stochastic_patch["max_events"] = hazard_max_events
            stochastic_patch["severity_level"] = hazard_severity

    base_scenario = yaml.safe_load((ROOT / experiment["scenario"]).read_text(encoding="utf-8"))
    base_scenario["network"]["exit_node_ids"] = usable_exit_node_ids(base_scenario)
    base_scenario["output"]["write_godot"] = False
    base_scenario["ambulance"] = {"num_ambulances": 0}
    set_generated_agents(base_scenario, num_agents)
    base_scenario["simulation"]["max_ticks"] = max_ticks
    base_scenario["behavior"]["departure_delay_max_ticks"] = departure_delay_max_ticks
    base_scenario["behavior"]["compliance_rate"] = compliance_rate
    base_scenario["behavior"]["rerouting_willingness"] = rerouting_willingness

    scenario_path = GENERATED_DIR / "maastricht.yaml"
    scenario_path.write_text(yaml.safe_dump(base_scenario, sort_keys=False), encoding="utf-8")
    experiment["scenario"] = str(scenario_path.relative_to(ROOT))
    out_path = GENERATED_DIR / "experiment.yaml"
    out_path.write_text(yaml.safe_dump(experiment, sort_keys=False), encoding="utf-8")
    return out_path


def count_finished_runs(results_dir: Path) -> int:
    if not results_dir.exists():
        return 0

    count = 0
    for _summary_path in results_dir.rglob("summary.csv"):
        count += 1
    return count


def progress_loop(results_dir: Path, total: int, interval: int, stop: threading.Event) -> None:
    start = time.monotonic()
    last = -1
    while not stop.wait(interval):
        # a run is treated as done once its summary file exists
        done = count_finished_runs(results_dir)
        elapsed_min = (time.monotonic() - start) / 60.0
        if done != last:
            print(f"[progress] {done}/{total} runs complete, elapsed={elapsed_min:.1f} min", file=sys.stderr, flush=True)
            last = done
        else:
            print(f"[progress] still running, {done}/{total} complete, elapsed={elapsed_min:.1f} min", file=sys.stderr, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--results-dir", default=None)
    parser.add_argument("--force-rerun", action="store_true")
    parser.add_argument("--progress-interval", type=int, default=30)
    parser.add_argument("--agents", type=int)
    parser.add_argument("--max-ticks", type=int)
    parser.add_argument("--departure-delay-max-ticks", type=int)
    parser.add_argument("--reroute-interval", type=int)
    parser.add_argument("--route-discovery-mode")
    parser.add_argument("--route-discovery-delay-ticks", type=int)
    parser.add_argument("--hazard-max-events", type=int)
    parser.add_argument("--hazard-severity", type=float)
    parser.add_argument("--congestion-weight", type=float)
    parser.add_argument("--compliance-rate", type=float)
    parser.add_argument("--rerouting-willingness", type=float)
    args = parser.parse_args()

    # command line values win, otherwise use the full-study defaults
    agents = DEFAULTS["agents"]
    if args.agents is not None:
        agents = args.agents

    max_ticks = DEFAULTS["max_ticks"]
    if args.max_ticks is not None:
        max_ticks = args.max_ticks

    departure_delay_max_ticks = DEFAULTS["departure_delay_max_ticks"]
    if args.departure_delay_max_ticks is not None:
        departure_delay_max_ticks = args.departure_delay_max_ticks

    reroute_interval = DEFAULTS["reroute_interval"]
    if args.reroute_interval is not None:
        reroute_interval = args.reroute_interval

    route_discovery_mode = DEFAULTS["route_discovery_mode"]
    if args.route_discovery_mode:
        route_discovery_mode = args.route_discovery_mode

    route_discovery_delay_ticks = DEFAULTS["route_discovery_delay_ticks"]
    if args.route_discovery_delay_ticks is not None:
        route_discovery_delay_ticks = args.route_discovery_delay_ticks

    hazard_max_events = DEFAULTS["hazard_max_events"]
    if args.hazard_max_events is not None:
        hazard_max_events = args.hazard_max_events

    hazard_severity = DEFAULTS["hazard_severity"]
    if args.hazard_severity is not None:
        hazard_severity = args.hazard_severity

    congestion_weight = DEFAULTS["congestion_weight"]
    if args.congestion_weight is not None:
        congestion_weight = args.congestion_weight

    compliance_rate = DEFAULTS["compliance_rate"]
    if args.compliance_rate is not None:
        compliance_rate = args.compliance_rate

    rerouting_willingness = DEFAULTS["rerouting_willingness"]
    if args.rerouting_willingness is not None:
        rerouting_willingness = args.rerouting_willingness

    if agents < 500:
        raise SystemExit("--agents must be at least 500 for the full study")

    experiment_path = generated_experiment_path(
        agents,
        max_ticks,
        departure_delay_max_ticks,
        reroute_interval,
        route_discovery_mode,
        route_discovery_delay_ticks,
        hazard_max_events,
        hazard_severity,
        congestion_weight,
        compliance_rate,
        rerouting_willingness,
    )
    if args.results_dir:
        results_name = args.results_dir
    elif (
        agents == DEFAULTS["agents"]
        and max_ticks == DEFAULTS["max_ticks"]
        and departure_delay_max_ticks == DEFAULTS["departure_delay_max_ticks"]
        and reroute_interval == DEFAULTS["reroute_interval"]
        and hazard_max_events == DEFAULTS["hazard_max_events"]
        and hazard_severity == DEFAULTS["hazard_severity"]
        and congestion_weight == DEFAULTS["congestion_weight"]
        and compliance_rate == DEFAULTS["compliance_rate"]
        and rerouting_willingness == DEFAULTS["rerouting_willingness"]
    ):
        results_name = DEFAULTS["results_dir"]
    else:
        results_name = f"results/information_routing_agents{agents}"

    results_dir = Path(results_name)
    if not results_dir.is_absolute():
        results_dir = ROOT / results_dir
    total = expected_runs(experiment_path)
    stop = threading.Event()
    monitor = None
    print(
        (
            f"[progress] starting {total} runs, agents={agents}, "
            f"max_ticks={max_ticks}, results={results_dir}"
        ),
        file=sys.stderr,
        flush=True,
    )
    if args.progress_interval > 0:
        monitor = threading.Thread(
            target=progress_loop,
            args=(results_dir, total, args.progress_interval, stop),
            daemon=True,
        )
        monitor.start()

    env = os.environ.copy()
    env["PYTHONPATH"] = f"{SRC}{os.pathsep}{env.get('PYTHONPATH', '')}".rstrip(os.pathsep)
    argv = [
        "python3",
        "-m",
        "flood_evac",
        "--experiment",
        str(experiment_path),
        "--results-dir",
        str(results_dir),
        "--workers",
        str(args.workers),
    ]
    if args.force_rerun:
        argv.append("--force-rerun")
    try:
        subprocess.run(argv, cwd=ROOT, env=env, check=True)
    finally:
        stop.set()
        if monitor is not None:
            monitor.join(timeout=1)
        done = count_finished_runs(results_dir)
        print(f"[progress] finished with {done}/{total} runs complete", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
