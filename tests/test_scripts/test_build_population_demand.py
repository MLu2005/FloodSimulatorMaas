# Main contributor: George
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point, Polygon

from scripts.build_population_demand import _map_zones_to_nodes, _origin_node_to_buurt


def _zones() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "buurtcode": ["BU1"],
            "buurtnaam": ["Testbuurt"],
            "wijkcode": ["WK1"],
            "gemeentecode": ["GM1"],
            "gemeentenaam": ["Maastricht"],
            "demand_weight": [100.0],
            "demand_weight_source": ["personenautos_totaal"],
            "aantal_inwoners": [200.0],
            "aantal_huishoudens": [80.0],
            "personenautos_totaal": [100.0],
            "zone_area_m2": [10_000.0],
        },
        geometry=[Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])],
        crs="EPSG:32631",
    )


def _nodes() -> gpd.GeoDataFrame:
    rows = [
        (1, 45.0, 45.0, "intersection"),
        (2, 50.0, 50.0, "intersection"),
        (3, 55.0, 55.0, "endpoint"),
        (4, 60.0, 60.0, "connector"),
        (9, 50.0, 52.0, "intersection"),
        (10, 150.0, 150.0, "intersection"),
    ]
    return gpd.GeoDataFrame(
        {
            "node_id": [row[0] for row in rows],
            "x": [row[1] for row in rows],
            "y": [row[2] for row in rows],
            "node_class": [row[3] for row in rows],
            "is_intersection": [row[3] == "intersection" for row in rows],
            "is_major_intersection": [False for _ in rows],
            "total_degree": [4 for _ in rows],
        },
        geometry=[Point(row[1], row[2]) for row in rows],
        crs="EPSG:32631",
    )


def test_zone_weight_is_spread_across_multiple_reachable_nodes():
    mapped = _map_zones_to_nodes(
        _zones(),
        _nodes(),
        exit_ids=[9],
        reachable_node_ids={1, 2, 3, 4, 9, 10},
        nodes_per_zone=3,
        zone_spread_factor=0.5,
        min_zone_spread_m=10.0,
        max_zone_spread_m=100.0,
    )

    assert len(mapped) == 3
    assert set(mapped["selected_node_id"]) == {1, 2, 3}
    assert mapped["mapping_method"].unique().tolist() == ["gaussian_nodes_inside_zone"]
    assert mapped["weight"].sum() == pytest.approx(100.0)
    assert mapped["allocation_share"].sum() == pytest.approx(1.0)


def test_origin_node_to_buurt_preserves_shared_origin_shares():
    mapped = _map_zones_to_nodes(
        _zones(),
        _nodes(),
        exit_ids=[9],
        reachable_node_ids={1, 2, 3, 4, 9, 10},
        nodes_per_zone=1,
        zone_spread_factor=0.5,
        min_zone_spread_m=10.0,
        max_zone_spread_m=100.0,
    )
    second = mapped.copy()
    second["zone_code"] = "BU2"
    second["zone_name"] = "Secondbuurt"
    second["weight"] = 300.0
    second["zone_weight"] = 300.0

    mapping = _origin_node_to_buurt(pd.concat([mapped, second], ignore_index=True))

    assert set(mapping["buurt_code"]) == {"BU1", "BU2"}
    shares = dict(zip(mapping["buurt_code"], mapping["origin_buurt_share"]))
    assert shares["BU1"] == pytest.approx(0.25)
    assert shares["BU2"] == pytest.approx(0.75)


def test_unreachable_nodes_are_not_used_for_fallback_mapping():
    zones = _zones()
    fallback = zones.copy()
    fallback["buurtcode"] = ["BU2"]
    fallback["buurtnaam"] = ["Fallbackbuurt"]
    fallback["demand_weight"] = [100.0]
    fallback["geometry"] = [Polygon([(200, 200), (300, 200), (300, 300), (200, 300)])]
    zones = gpd.GeoDataFrame(
        list(zones.itertuples(index=False)) + list(fallback.itertuples(index=False)),
        columns=zones.columns,
        crs=zones.crs,
    )

    mapped = _map_zones_to_nodes(
        zones,
        _nodes(),
        exit_ids=[],
        reachable_node_ids={1, 2},
        nodes_per_zone=2,
        zone_spread_factor=0.5,
        min_zone_spread_m=10.0,
        max_zone_spread_m=100.0,
    )
    fallback_rows = mapped[mapped["zone_code"].eq("BU2")]

    assert set(fallback_rows["selected_node_id"]) == {1, 2}
    assert fallback_rows["mapping_method"].unique().tolist() == [
        "nearest_maastricht_node_no_node_inside_zone"
    ]
    assert fallback_rows["allocation_method"].unique().tolist() == ["uniform_fallback"]
    assert fallback_rows["weight"].sum() == pytest.approx(100.0)
    assert fallback_rows["weight"].tolist() == pytest.approx([50.0, 50.0])
