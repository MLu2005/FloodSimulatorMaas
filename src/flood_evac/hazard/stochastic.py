"""
The Stochastic Hazard Generator

This builds flood events dynamically based on the geography of the road network.
Supports two modes:

1. **elevation_only** (default): Targets lowest-lying roads based on terrain elevation
2. **river_adjacent**: Starts near water bodies and propagates outward through the network

If no terrain data is found, it falls back to a uniform random distribution.
"""
from __future__ import annotations

from pathlib import Path
from collections import Counter
from typing import Any, TYPE_CHECKING

import numpy as np

from flood_evac.config.models import FloodEvent, ImpactType, SimulationConfig, StochasticHazardConfig

if TYPE_CHECKING:
    from flood_evac.network.loader import CanonicalNetwork


# Fixed probability distribution over ImpactType for generated events.
_IMPACT_PROBS = [0.60, 0.25, 0.15]  # CLOSED, SPEED_REDUCTION, CAPACITY_REDUCTION
_IMPACT_TYPES = [ImpactType.CLOSED, ImpactType.SPEED_REDUCTION, ImpactType.CAPACITY_REDUCTION]
_IMPACT_FACTORS = {
    ImpactType.CLOSED: 0.0,
    ImpactType.SPEED_REDUCTION: 0.4,
    ImpactType.CAPACITY_REDUCTION: 0.5,
}


class StochasticFloodGenerator:
    """
    Spins up randomized flood events based on road elevation

    It grabs the lowest-lying roads (how many depends on `severity_level`) and 
    slaps them with a random impact (closure, speed bump, capacity drop) at a 
    random tick early in the simulation

    Args:
        config: The hazard settings (severity and where to find the terrain data)
        sim_config: The main sim config, needed to know how many ticks we have to work with
        seed: Keeps the stochastic chaos predictable across runs
        canonical_network: Optional CanonicalNetwork for river-adjacent flood mode.
    """

    # writer: Omar
    def __init__(
        self,
        config: StochasticHazardConfig,
        sim_config: SimulationConfig,
        seed: int,
        canonical_network=None,  # Optional for river_adjacent mode
    ) -> None:
        self._config = config
        self._max_ticks = sim_config.max_ticks
        self._rng = np.random.default_rng(seed)
        self._canonical_network = canonical_network

    # writer: Omar
    def generate(self, edge_ids: list[int]) -> list[FloodEvent]:
        """
        Build the actual list of disasters for this run

        Args:
            edge_ids: Every single road in our network. We need them all to figure 
                      out which ones are the most vulnerable

        Returns:
            A list of ready-to-fire `FloodEvent` objects. Can be empty if the 
            severity is turned all the way down
        """
        if not edge_ids or self._config.severity_level <= 0.0:
            return []

        n_affected = int(self._config.severity_level * len(edge_ids))
        if self._config.max_events is not None:
            n_affected = min(n_affected, self._config.max_events)
        if n_affected == 0:
            return []

        susceptibility = self._load_susceptibility(edge_ids)

        # Sort edges by susceptibility descending — most vulnerable first.
        sorted_edges = sorted(edge_ids, key=lambda eid: susceptibility.get(eid, 0.5), reverse=True)
        selected = sorted_edges[:n_affected]

        # Onset ordered by susceptibility = a flood front, not random point
        # events (audit 4.3). The lowest-lying / most-susceptible edge (rank 0)
        # floods first near tick 0; higher ground floods progressively later,
        # spread across the first third of the run. Small jitter so ties do not
        # all fire on the exact same tick.
        tick_max = max(1, self._max_ticks // 3)
        n = len(selected)

        events: list[FloodEvent] = []
        for rank, edge_id in enumerate(selected):
            frac = rank / max(1, n - 1)  # 0.0 (most susceptible) .. 1.0 (least)
            base_tick = int(frac * (tick_max - 1)) if tick_max > 1 else 0
            jitter = int(self._rng.integers(0, max(1, tick_max // 10 + 1)))
            tick = min(self._max_ticks - 1, base_tick + jitter)

            # Assign impact type from fixed distribution
            impact_idx = int(self._rng.choice(len(_IMPACT_TYPES), p=_IMPACT_PROBS))
            impact = _IMPACT_TYPES[impact_idx]
            factor = _IMPACT_FACTORS[impact]

            events.append(FloodEvent(edge_id=edge_id, tick=tick, impact=impact, factor=factor))

        return events

    # writer: Omar
    def _load_susceptibility(self, edge_ids: list[int]) -> dict[int, float]:
        """
        Read the terrain data and figure out how vulnerable each road is

        The math is simple: lower elevation = higher susceptibility score
        If the parquet file is missing or a road doesn't have data, we just 
        shrug and give it a middle-of-the-road 0.5 score

        Args:
            edge_ids: The roads we need scores for

        Returns:
            A dictionary mapping `edge_id` to a danger score from 0.0 (safe) to 1.0 (doomed)
        """
        # Use river-adjacent flood mode if configured
        if self._config.flood_type == "river_adjacent" and self._canonical_network is not None:
            from flood_evac.hazard.river_adjacent import calculate_susceptibility
            
            water_parquet_path = self._config.susceptibility_source
            max_distance_m = getattr(self._config, "river_adjacent_distance", 50.0)
            
            return calculate_susceptibility(
                self._canonical_network,
                water_parquet_path=water_parquet_path,
                max_distance_m=max_distance_m,
            )
        
        # Fallback to elevation-only mode
        source_path = Path(self._config.susceptibility_source)
        if not source_path.exists():
            return {eid: 0.5 for eid in edge_ids}

        try:
            import pandas as pd

            df = pd.read_parquet(source_path, columns=["edge_id", "z_mean"])
            df = df[df["edge_id"].isin(edge_ids)].copy()
            df["z_mean"] = df["z_mean"].fillna(df["z_mean"].median())

            z_min = df["z_mean"].min()
            z_max = df["z_mean"].max()
            if z_max == z_min:
                df["susceptibility"] = 0.5
            else:
                df["susceptibility"] = 1.0 - (df["z_mean"] - z_min) / (z_max - z_min)

            score_map = dict(zip(df["edge_id"], df["susceptibility"]))
            # Fallback for edges not in the parquet
            return {eid: score_map.get(eid, 0.5) for eid in edge_ids}

        except Exception:
            return {eid: 0.5 for eid in edge_ids}


def summarize_events(events: list[FloodEvent]) -> dict[str, Any]:
    """Return compact diagnostics for a generated flood-event list."""
    if not events:
        return {
            "events": 0,
            "unique_edges": 0,
            "impact_counts": {},
            "first_tick": None,
            "last_tick": None,
        }
    return {
        "events": len(events),
        "unique_edges": len({event.edge_id for event in events}),
        "impact_counts": dict(Counter(event.impact.value for event in events)),
        "first_tick": min(event.tick for event in events),
        "last_tick": max(event.tick for event in events),
    }
