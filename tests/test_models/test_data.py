
#Tests for pure dataclass domain models: PacketStatus, TickSnapshot, SimulationResult


import pytest

try:
    from flood_evac.models.data import PacketStatus, SimulationResult, TickSnapshot
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.models.data not yet implemented",
)


class TestPacketStatus:
    #packetStatus enum has all 6 lifecycle values

    def test_all_status_values_exist(self):
        #packetStatus has WAITING, AT_NODE, IN_TRANSIT, IN_QUEUE, EVACUATED, and TRAPPED
        assert hasattr(PacketStatus, "WAITING")
        assert hasattr(PacketStatus, "AT_NODE")
        assert hasattr(PacketStatus, "IN_TRANSIT")
        assert hasattr(PacketStatus, "IN_QUEUE")
        assert hasattr(PacketStatus, "EVACUATED")
        assert hasattr(PacketStatus, "TRAPPED")
        assert len(PacketStatus) == 6


def test_no_pydantic_in_data_module():
    #data.py without import pydantic
    import importlib
    import importlib.util
    spec = importlib.util.find_spec("flood_evac.models.data")
    import ast
    import pathlib
    src = pathlib.Path(spec.origin).read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "pydantic" not in alias.name, "pydantic imported in data.py"
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    assert "pydantic" not in node.module, "pydantic imported in data.py"


class TestTickSnapshot:
    #TickSnapshot dataclass construction

    def test_tick_snapshot_constructs(self):
       #TickSnapshot(tick=0, ...) constructs without error
        snap = TickSnapshot(
            tick=0,
            waiting=10,
            at_node=0,
            in_transit=0,
            in_queue=0,
            evacuated=0,
            trapped=0,
        )
        assert snap.tick == 0
        assert snap.waiting == 10
        assert snap.evacuated == 0

    def test_tick_snapshot_is_dataclass(self):
        #TickSnapshot has __dataclass_fields__
        assert hasattr(TickSnapshot, "__dataclass_fields__")


class TestSimulationResult:
    #SimulationResult dataclass construction and defaults

    def test_simulation_result_constructs(self):
        #SimulationResult with all defaults constructs without error
        result = SimulationResult(
            snapshots=[],
            clearance_time=None,
            total_evacuated=0,
            total_trapped=0,
            mean_travel_time=None,
            bottleneck_edges=[],
        )
        assert result.snapshots == []
        assert result.clearance_time is None
        assert result.total_evacuated == 0

    def test_simulation_result_snapshots_is_list(self):
        #simulationResult.snapshots is a list
        result = SimulationResult()
        snap = TickSnapshot(
            tick=1,
            waiting=0,
            at_node=0,
            in_transit=5,
            in_queue=0,
            evacuated=0,
            trapped=0,
        )
        result.snapshots.append(snap)
        assert len(result.snapshots) == 1

    def test_two_results_have_independent_snapshots(self):
       #two SimulationResult instances do not share the same snapshots list
        r1 = SimulationResult()
        r2 = SimulationResult()
        snap = TickSnapshot(tick=0, waiting=1, at_node=0, in_transit=0, in_queue=0, evacuated=0, trapped=0)
        r1.snapshots.append(snap)
        assert len(r2.snapshots) == 0
