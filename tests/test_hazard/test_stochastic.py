#Tests for StochasticFloodGenerator (HAZ-04) and build_hazard_schedule toggle (HAZ-05)
import pytest
from flood_evac.config.models import (
    FloodEvent, HazardConfig, ImpactType, SimulationConfig, StochasticHazardConfig
)
from flood_evac.hazard import FloodScheduleManager, build_hazard_schedule
from flood_evac.hazard.stochastic import StochasticFloodGenerator


EDGE_IDS = list(range(1, 21))  # 20 edges for testing


def test_generate_count_matches_severity():
    #HAZ-04: generated event count = floor
    cfg = StochasticHazardConfig(severity_level=0.3, susceptibility_source="nonexistent.parquet")
    gen = StochasticFloodGenerator(cfg, SimulationConfig(), seed=42)
    events = gen.generate(EDGE_IDS)
    expected = int(0.3 * len(EDGE_IDS))
    assert len(events) == expected


def test_generate_events_are_valid_flood_events():
    #HAZ-04: all generated events have valid fields
    cfg = StochasticHazardConfig(severity_level=0.5, susceptibility_source="nonexistent.parquet")
    gen = StochasticFloodGenerator(cfg, SimulationConfig(), seed=0)
    events = gen.generate(EDGE_IDS)
    for e in events:
        assert isinstance(e, FloodEvent)
        assert e.edge_id in EDGE_IDS
        assert e.tick >= 0
        assert isinstance(e.impact, ImpactType)
        assert 0.0 <= e.factor <= 1.0


def test_generate_is_reproducible_with_same_seed():
    #HAZ-04: same seed mewans identical output
    cfg = StochasticHazardConfig(severity_level=0.4, susceptibility_source="nonexistent.parquet")
    gen1 = StochasticFloodGenerator(cfg, SimulationConfig(), seed=99)
    gen2 = StochasticFloodGenerator(cfg, SimulationConfig(), seed=99)
    events1 = gen1.generate(EDGE_IDS)
    events2 = gen2.generate(EDGE_IDS)
    assert [(e.edge_id, e.tick, e.impact, e.factor) for e in events1] == \
           [(e.edge_id, e.tick, e.impact, e.factor) for e in events2]


def test_generate_severity_zero_produces_no_events():
    #HAZ-04: severity=0 means empty event list
    cfg = StochasticHazardConfig(severity_level=0.0, susceptibility_source="nonexistent.parquet")
    gen = StochasticFloodGenerator(cfg, SimulationConfig(), seed=1)
    assert gen.generate(EDGE_IDS) == []


def test_generate_severity_one_covers_all_edges():
    #HAZ-04: severity=1 means all edges have events
    cfg = StochasticHazardConfig(severity_level=1.0, susceptibility_source="nonexistent.parquet")
    gen = StochasticFloodGenerator(cfg, SimulationConfig(), seed=2)
    events = gen.generate(EDGE_IDS)
    assert len(events) == len(EDGE_IDS)
    assert {e.edge_id for e in events} == set(EDGE_IDS)


def test_generate_respects_max_events_cap():
    cfg = StochasticHazardConfig(
        severity_level=1.0,
        susceptibility_source="nonexistent.parquet",
        max_events=3,
    )
    gen = StochasticFloodGenerator(cfg, SimulationConfig(), seed=2)
    events = gen.generate(EDGE_IDS)
    assert len(events) == 3


def test_factory_toggle_deterministic():
    #HAZ-05: stochastic=none leads to uses static events list
    static_events = [
        FloodEvent(edge_id=1, tick=0, impact=ImpactType.CLOSED, factor=0.0)
    ]
    config = HazardConfig(events=static_events, stochastic=None)
    schedule = build_hazard_schedule(config, SimulationConfig(), EDGE_IDS, seed=0)
    assert isinstance(schedule, FloodScheduleManager)
    result = schedule.get_events_at_tick(0)
    assert len(result) == 1
    assert result[0].edge_id == 1


def test_factory_toggle_stochastic():
    #HAZ-05: stochastic config present ->  uses generator, ignores static events
    static_events = [
        FloodEvent(edge_id=99, tick=0, impact=ImpactType.CLOSED, factor=0.0)
    ]
    stoch_cfg = StochasticHazardConfig(severity_level=0.5, susceptibility_source="nonexistent.parquet")
    config = HazardConfig(events=static_events, stochastic=stoch_cfg)
    schedule = build_hazard_schedule(config, SimulationConfig(), EDGE_IDS, seed=42)
    assert isinstance(schedule, FloodScheduleManager)
    # Edge 99 is not in EDGE_IDS, if static events were used, tick 0 would return edge 99
    # With stochastic mode, events come only from EDGE_IDS
    all_events = [e for t in range(3600) for e in schedule.get_events_at_tick(t)]
    assert all(e.edge_id in EDGE_IDS for e in all_events)


def test_onset_ordered_by_susceptibility_front(tmp_path):
    #audit 4.3: low-elevation (most susceptible) edges flood earliest, higher
    #ground later — a propagating front, not random ticks. With a real terrain
    #parquet, mean onset tick of the lowest-elevation third < highest third.
    import pandas as pd
    edge_ids = list(range(1, 31))
    # z_mean ascending with edge_id: edge 1 lowest (most susceptible) .. edge 30 highest
    df = pd.DataFrame({"edge_id": edge_ids, "z_mean": [float(e) for e in edge_ids]})
    src = tmp_path / "susc.parquet"
    df.to_parquet(src)

    cfg = StochasticHazardConfig(severity_level=1.0, susceptibility_source=str(src))
    gen = StochasticFloodGenerator(cfg, SimulationConfig(max_ticks=900), seed=7)
    events = gen.generate(edge_ids)
    tick_by_edge = {e.edge_id: e.tick for e in events}

    low_third = [tick_by_edge[e] for e in edge_ids[:10]]    # lowest elevation
    high_third = [tick_by_edge[e] for e in edge_ids[-10:]]  # highest elevation
    assert sum(low_third) / len(low_third) < sum(high_third) / len(high_third)
