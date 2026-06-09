# Main contributor: George
import math

import pandas as pd
import pytest

from flood_evac.analysis import zone_risk


def test_summarize_run_zone_risk_uses_origin_buurt_shares():
    agents = pd.DataFrame({
        "agent_id": [1, 2, 3],
        "origin_node": [10, 10, 20],
        "status": ["EVACUATED", "TRAPPED", "EVACUATED"],
        "travel_time_sec": [100.0, None, 300.0],
        "exposure_ticks": [0, 4, 2],
    })
    mapping = pd.DataFrame({
        "origin_node": [10, 10, 20],
        "buurt_code": ["BU1", "BU2", "BU2"],
        "buurt_name": ["One", "Two", "Two"],
        "origin_buurt_share": [0.25, 0.75, 1.0],
    })

    out = zone_risk.summarize_run_zone_risk(agents, mapping, run_id="r0", seed=0)
    rows = {row.buurt_code: row for row in out.itertuples(index=False)}

    assert rows["BU1"].agent_count == pytest.approx(0.5)
    assert rows["BU1"].trapped_rate_pct == pytest.approx(50.0)
    assert rows["BU1"].mean_travel_time_sec == pytest.approx(100.0)
    assert rows["BU1"].mean_exposure_ticks == pytest.approx(2.0)

    assert rows["BU2"].agent_count == pytest.approx(2.5)
    assert rows["BU2"].trapped_agents == pytest.approx(0.75)
    assert rows["BU2"].trapped_rate_pct == pytest.approx(30.0)


def test_summarize_zone_risk_ranks_by_trapped_rate_then_exposure():
    per_run = pd.DataFrame({
        "run_id": ["r0", "r0", "r1", "r1"],
        "seed": [0, 0, 1, 1],
        "buurt_code": ["A", "B", "A", "B"],
        "buurt_name": ["Alpha", "Beta", "Alpha", "Beta"],
        "agent_count": [10.0, 10.0, 10.0, 10.0],
        "trapped_agents": [2.0, 2.0, 2.0, 2.0],
        "trapped_rate_pct": [20.0, 20.0, 20.0, 20.0],
        "mean_travel_time_sec": [100.0, 100.0, 100.0, 100.0],
        "mean_exposure_ticks": [1.0, 5.0, 1.0, 5.0],
    })

    out = zone_risk.summarize_zone_risk_from_run_table(per_run)

    assert out.loc[0, "buurt_code"] == "B"
    assert out.loc[0, "risk_rank"] == 1
    assert out.loc[0, "seed_count"] == 2


def test_concentration_metrics_top_share_and_gini():
    zones = pd.DataFrame({"trapped_agents": [10.0, 0.0, 30.0, 60.0]})

    out = zone_risk.concentration_metrics(zones, top_k=2)

    assert out["top_k_share"] == pytest.approx(0.9)
    assert math.isclose(out["gini"], 0.5)


def test_summarize_zone_risk_filters_index_experiment(tmp_path, make_run, make_index):
    base = tmp_path / "results"
    agents_a = [
        {"agent_id": 1, "origin_node": 10, "departure_tick": 0, "arrival_tick": 10,
         "status": "EVACUATED", "route_length_m": 1.0, "travel_time_sec": 10.0,
         "exposure_ticks": 0, "num_vehicles": 1, "departure_delay": 0,
         "effective_departure_tick": 0, "compliance_rate": 1.0,
         "information_access": 1.0, "rerouting_willingness": 1.0,
         "vehicle_type": "car", "risk_tolerance": 0.5,
         "max_flood_depth_crossable": 0.3, "evacuation_order_adherence": 1.0,
         "local_knowledge": 0.3, "panic_level": 0.2, "household_size": 1},
    ]
    agents_b = [{**agents_a[0], "agent_id": 2, "status": "TRAPPED", "travel_time_sec": ""}]
    make_run(
        base, scenario="s", seed=0, config_hash="ha", clearance_time=10,
        total_evacuated=1, total_trapped=0, mean_travel_time=10.0, agents=agents_a,
    )
    make_run(
        base, scenario="s", seed=1, config_hash="hb", clearance_time=None,
        total_evacuated=0, total_trapped=1, mean_travel_time=0.0, agents=agents_b,
    )
    make_index(base, [
        {"scenario": "s", "experiment_id": "keep", "variant": "a",
         "params_json": "{}", "seed": 0, "config_hash": "ha",
         "clearance_time": 10, "total_evacuated": 1, "total_trapped": 0},
        {"scenario": "s", "experiment_id": "drop", "variant": "b",
         "params_json": "{}", "seed": 1, "config_hash": "hb",
         "clearance_time": "", "total_evacuated": 0, "total_trapped": 1},
    ])
    mapping_path = tmp_path / "origin_node_to_buurt.parquet"
    pd.DataFrame({
        "origin_node": [10],
        "buurt_code": ["BU1"],
        "buurt_name": ["One"],
        "origin_buurt_share": [1.0],
    }).to_parquet(mapping_path, index=False)

    out, per_run = zone_risk.summarize_zone_risk(
        base,
        mapping_path,
        experiment_id="keep",
    )

    assert len(per_run) == 1
    assert out.loc[0, "trapped_rate_pct"] == pytest.approx(0.0)
