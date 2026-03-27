"""
Stochastic flood event generator for the flood evacuation simulation engine.

StochasticFloodGenerator produces FloodEvent objects from geographic
susceptibility data (edge elevation). Low-elevation edges receive higher
failure probability. Falls back to uniform susceptibility if terrain data
is unavailable.

Deferred (v2 scope):
- Water-proximity features beyond elevation
- Per-seed multi-realization sampling
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from flood_evac.config.models import FloodEvent, ImpactType, SimulationConfig, StochasticHazardConfig


# Fixed probability distribution over ImpactType for generated events.
_IMPACT_PROBS = [0.60, 0.25, 0.15]  # CLOSED, SPEED_REDUCTION, CAPACITY_REDUCTION
_IMPACT_TYPES = [ImpactType.CLOSED, ImpactType.SPEED_REDUCTION, ImpactType.CAPACITY_REDUCTION]
_IMPACT_FACTORS = {
    ImpactType.CLOSED: 0.0,
    ImpactType.SPEED_REDUCTION: 0.4,
    ImpactType.CAPACITY_REDUCTION: 0.5,
}


class StochasticFloodGenerator:
    """Generates flood events stochastically from geographic susceptibility.

    Susceptibility is derived from edge elevation: lower elevation → higher
    flood probability. The generator selects the top `severity_level` fraction
    of edges by susceptibility and assigns each a random impact type and tick.

    If the terrain parquet file is unavailable, uniform susceptibility (0.5 for
    all edges) is used as a fallback.

    Args:
        config: StochasticHazardConfig with severity_level and susceptibility_source.
        sim_config: SimulationConfig providing max_ticks for tick distribution.
        seed: Integer random seed for reproducibility.
    """

    def __init__(
        self,
        config: StochasticHazardConfig,
        sim_config: SimulationConfig,
        seed: int,
    ) -> None:
        self._config = config
        self._max_ticks = sim_config.max_ticks
        self._rng = np.random.default_rng(seed)

    def generate(self, edge_ids: list[int]) -> list[FloodEvent]:
        """Generate flood events for the given edge IDs.

        Selects the top `severity_level` fraction of edges by susceptibility
        and creates one FloodEvent per selected edge.

        Args:
            edge_ids: Complete list of edge IDs in the canonical network.

        Returns:
            List of FloodEvent objects consumable by FloodScheduleManager.
            Returns empty list if severity_level=0.0 or edge_ids is empty.
        """
        if not edge_ids or self._config.severity_level <= 0.0:
            return []

        n_affected = int(self._config.severity_level * len(edge_ids))
        if n_affected == 0:
            return []

        susceptibility = self._load_susceptibility(edge_ids)

        # Sort edges by susceptibility descending — most vulnerable first.
        sorted_edges = sorted(edge_ids, key=lambda eid: susceptibility.get(eid, 0.5), reverse=True)
        selected = sorted_edges[:n_affected]

        events: list[FloodEvent] = []
        for edge_id in selected:
            # Assign random tick in first third of simulation
            tick_max = max(1, self._max_ticks // 3)
            tick = int(self._rng.integers(0, tick_max))

            # Assign impact type from fixed distribution
            impact_idx = int(self._rng.choice(len(_IMPACT_TYPES), p=_IMPACT_PROBS))
            impact = _IMPACT_TYPES[impact_idx]
            factor = _IMPACT_FACTORS[impact]

            events.append(FloodEvent(edge_id=edge_id, tick=tick, impact=impact, factor=factor))

        return events

    def _load_susceptibility(self, edge_ids: list[int]) -> dict[int, float]:
        """Load susceptibility scores from terrain parquet, or use fallback.

        Susceptibility = 1.0 - normalized_elevation:
            lower elevation → higher susceptibility → higher failure probability.

        Falls back to uniform 0.5 for all edges if terrain file is absent,
        or if an edge has no elevation data (NaN → 0.5 after fillna).

        Args:
            edge_ids: Edge IDs to compute susceptibility for.

        Returns:
            Dict mapping edge_id → susceptibility score in [0.0, 1.0].
        """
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
