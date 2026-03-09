from __future__ import annotations
import shutil
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
BACKUP = ROOT / "_backup_bootstrap"

def write(path: Path, content: str, overwrite: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        print(f"[SKIP]  {path.relative_to(ROOT)} exists")
        return
    path.write_text(dedent(content).lstrip(), encoding="utf-8")
    print(f"[WRITE] {path.relative_to(ROOT)}")

def ensure_init(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    init = path / "__init__.py"
    if not init.exists():
        init.write_text("", encoding="utf-8")
        print(f"[INIT]  {init.relative_to(ROOT)}")

def backup_if_exists(path: Path) -> None:
    if not path.exists():
        return
    target = BACKUP / path.relative_to(ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target))
    print(f"[BACKUP] {path.relative_to(ROOT)} -> {target.relative_to(ROOT)}")

def main():
    print("== Bootstrapping simulation engine structure ==")
    BACKUP.mkdir(exist_ok=True)

    # 1) Backup legacy folders that should not exist
    for legacy in [
        SRC / "s.engine",
        SRC / "s.scenarios",
        SRC / "simulation.engine",
        SRC / "simulation.scenarios",
        SRC / "sim_engine",
        SRC / "sim_scenarios",
    ]:
        backup_if_exists(legacy)

    # 2) Create target package structure
    sim = SRC / "simulation"
    world = sim / "world"
    routing = sim / "routing"
    engine = sim / "engine"
    scenarios = sim / "scenarios"
    io = sim / "io"
    transit = sim / "transit"

    for p in [sim, world, routing, engine, scenarios, io, transit]:
        ensure_init(p)

    # 3) Create scenario loader + default dev.yaml (only if missing)
    write(scenarios / "load.py", """
    from __future__ import annotations
    from dataclasses import dataclass
    import yaml

    @dataclass
    class Scenario:
        name: str = "dev"
        tick_dt_s: float = 0.25
        out_dir: str = "data/runs/dev"

        # później dopniemy:
        # date: str = "2026-02-20"
        # route_short_names: list[str] = None

    def load_scenario(path: str) -> Scenario:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return Scenario(**data)
    """)

    write(scenarios / "dev.yaml", """
    name: dev
    tick_dt_s: 0.25
    out_dir: data/runs/dev
    """)

    # 4) Engine state model (snapshot)
    write(engine / "state.py", """
    from __future__ import annotations
    from dataclasses import dataclass, field
    from typing import Any

    @dataclass(frozen=True)
    class BusSnapshot:
        bus_id: str
        route_id: str | None = None
        trip_id: str | None = None
        lat: float | None = None
        lon: float | None = None
        next_stop_id: str | None = None
        delay_s: float = 0.0
        occupancy: int = 0

    @dataclass(frozen=True)
    class SimState:
        tick: int
        status: str
        buses: list[BusSnapshot] = field(default_factory=list)
        metrics: dict[str, Any] = field(default_factory=dict)
    """)

    # 5) World models (obiekty)
    write(world / "models.py", """
    from __future__ import annotations
    from dataclasses import dataclass
    from typing import Any

    @dataclass(frozen=True)
    class Stop:
        stop_id: str
        name: str
        lat: float
        lon: float
        graph_node: int | None = None

    @dataclass(frozen=True)
    class Building:
        building_id: str
        # na razie trzymamy geo jako dict (GeoJSON). Później przejdziemy na shapely.
        geometry: dict[str, Any]
        height_m: float | None = None
        population_est: int | None = None
        kind: str | None = None  # residential/office/other

    @dataclass
    class RoadGraph:
        # networkx graph (osmnx)
        graph: Any

    @dataclass(frozen=True)
    class Route:
        route_id: str
        short_name: str
        stop_ids: list[str]
        # path po grafie (na razie puste, wypełni router)
        path_nodes: list[int] | None = None
    """)

    # 6) World loader (na razie minimalny, ale “prawdziwy”)
    write(world / "loader.py", """
    from __future__ import annotations
    from dataclasses import dataclass
    from pathlib import Path
    import pandas as pd

    import networkx as nx
    import osmnx as ox

    from .models import RoadGraph, Stop

    @dataclass(frozen=True)
    class WorldData:
        road: RoadGraph
        stops: dict[str, Stop]

    def load_road_graph(graphml_path: str | Path) -> RoadGraph:
        g = ox.load_graphml(filepath=str(graphml_path))
        # upewniamy się, że to DiGraph/Multigraph jak w osmnx
        return RoadGraph(graph=g)

    def load_stops_mapped(csv_path: str | Path) -> dict[str, Stop]:
        df = pd.read_csv(csv_path)
        # wymagane kolumny (z Twoich skryptów): stop_id, stop_name, stop_lat, stop_lon, nearest_node
        required = {"stop_id", "stop_name", "stop_lat", "stop_lon"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"Stops CSV missing columns: {missing}. Have: {list(df.columns)}")

        node_col = "nearest_node" if "nearest_node" in df.columns else None

        stops: dict[str, Stop] = {}
        for _, r in df.iterrows():
            stops[str(r["stop_id"])] = Stop(
                stop_id=str(r["stop_id"]),
                name=str(r["stop_name"]),
                lat=float(r["stop_lat"]),
                lon=float(r["stop_lon"]),
                graph_node=int(r[node_col]) if node_col and pd.notna(r[node_col]) else None
            )
        return stops

    def load_world(graphml_path: str | Path, stops_mapped_csv: str | Path) -> WorldData:
        road = load_road_graph(graphml_path)
        stops = load_stops_mapped(stops_mapped_csv)
        return WorldData(road=road, stops=stops)
    """)

    # 7) Routing (szkielet – jutro dopniemy najkrótsze ścieżki stop->stop)
    write(routing / "router.py", """
    from __future__ import annotations
    from dataclasses import dataclass
    import networkx as nx

    from simulation.world.models import RoadGraph

    @dataclass
    class Router:
        road: RoadGraph

        def shortest_path_nodes(self, src_node: int, dst_node: int, weight: str = "length") -> list[int]:
            # osmnx graphs mają często atrybut "length" w metrach
            return nx.shortest_path(self.road.graph, src_node, dst_node, weight=weight)
    """)

    # 8) Update engine/engine.py only if it doesn't exist (żeby nie nadpisać Twojej wersji)
    write(engine / "engine.py", """
    from __future__ import annotations
    from dataclasses import dataclass
    from pathlib import Path
    import json
    import threading
    import time

    from .state import SimState

    @dataclass
    class EngineConfig:
        tick_dt_s: float = 0.25
        out_dir: str = "data/runs/dev"
        out_file: str = "sim_state.json"

    class SimulationEngine:
        def __init__(self, cfg: EngineConfig):
            self.cfg = cfg
            self._stop = threading.Event()
            self._thread: threading.Thread | None = None
            self._tick = 0
            self._status = "idle"

            Path(self.cfg.out_dir).mkdir(parents=True, exist_ok=True)

        @property
        def state(self) -> SimState:
            # na razie buses puste; jutro bus agent
            return SimState(tick=self._tick, status=self._status, buses=[], metrics={})

        def start(self) -> None:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._status = "running"
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

        def stop(self) -> None:
            self._stop.set()
            self._status = "stopped"
            self._write_state()

        def _loop(self) -> None:
            while not self._stop.is_set():
                self._tick += 1
                self._write_state()
                time.sleep(self.cfg.tick_dt_s)

        def _write_state(self) -> None:
            out_path = Path(self.cfg.out_dir) / self.cfg.out_file
            tmp_path = out_path.with_suffix(".tmp")

            # serializacja: dataclass -> dict
            payload = {
                "tick": self.state.tick,
                "status": self.state.status,
                "buses": [b.__dict__ for b in self.state.buses],
                "metrics": self.state.metrics,
            }

            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            tmp_path.replace(out_path)
    """)

    # 9) Quick sanity checker (optional runner)
    write(sim / "check_env.py", """
    from __future__ import annotations
    import importlib

    mods = ["osmnx", "networkx", "pandas", "yaml"]
    for m in mods:
        try:
            importlib.import_module(m)
            print(f"[OK] {m}")
        except Exception as e:
            print(f"[FAIL] {m}: {e}")
    """)

    print("\\n== Done. Next steps ==")
    print("1) Ensure deps: pip install osmnx networkx pandas pyyaml")
    print("2) Run UI: cd src && python -m ui.app")
    print("3) Next: implement load_world() wiring to your real data paths + first routing test")

if __name__ == "__main__":
    main()