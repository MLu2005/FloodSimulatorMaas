from __future__ import annotations
from dataclasses import dataclass
import yaml


@dataclass
class Scenario:
    name: str = "dev"
    tick_dt_s: float = 0.25
    out_dir: str = "data/runs/dev"


def load_scenario(path: str) -> Scenario:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return Scenario(**data)