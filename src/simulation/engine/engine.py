from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import json
import threading
import time


@dataclass
class EngineConfig:
    tick_dt_s: float = 0.25
    out_dir: str = "data/runs/dev"
    out_file: str = "sim_state.json"


@dataclass
class SimState:
    tick: int = 0
    status: str = "idle"
    # miejsce na przyszłe pola:
    # buses: list[dict] = None
    # metrics: dict = None


class SimulationEngine:
    def __init__(self, cfg: EngineConfig):
        self.cfg = cfg
        self.state = SimState()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        Path(self.cfg.out_dir).mkdir(parents=True, exist_ok=True)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.state.status = "running"
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.state.status = "stopped"
        self._write_state()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self.state.tick += 1
            self._write_state()
            time.sleep(self.cfg.tick_dt_s)

    def _write_state(self) -> None:
        payload = asdict(self.state)
        out_path = Path(self.cfg.out_dir) / self.cfg.out_file
        tmp_path = out_path.with_suffix(".tmp")

        # atomowy zapis (żeby UI nie czytało połowy pliku)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        tmp_path.replace(out_path)