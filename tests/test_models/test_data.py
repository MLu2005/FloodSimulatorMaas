"""
Tests for pure dataclass domain models: PacketStatus, Packet, TickSnapshot, SimulationResult.

These models have no Pydantic dependency — stdlib only.
"""
import pytest

try:
    from flood_evac.models.data import Packet, PacketStatus, SimulationResult, TickSnapshot
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.models.data not yet implemented",
)


class TestPacketStatus:
    """PacketStatus enum has all 6 lifecycle values."""

    def test_all_status_values_exist(self):
        """PacketStatus has WAITING, AT_NODE, IN_TRANSIT, IN_QUEUE, EVACUATED, TRAPPED."""
        assert hasattr(PacketStatus, "WAITING")
        assert hasattr(PacketStatus, "AT_NODE")
        assert hasattr(PacketStatus, "IN_TRANSIT")
        assert hasattr(PacketStatus, "IN_QUEUE")
        assert hasattr(PacketStatus, "EVACUATED")
        assert hasattr(PacketStatus, "TRAPPED")
        assert len(PacketStatus) == 6


class TestPacket:
    """Packet dataclass construction and defaults."""

    def test_packet_constructs_with_defaults(self):
        """Packet(1, 42, 5, 0) has status=WAITING, current_node_id=None, route=[]."""
        p = Packet(packet_id=1, origin_node_id=42, num_vehicles=5, departure_tick=0)
        assert p.packet_id == 1
        assert p.origin_node_id == 42
        assert p.num_vehicles == 5
        assert p.departure_tick == 0
        assert p.status == PacketStatus.WAITING
        assert p.current_node_id is None
        assert p.route == []

    def test_packet_is_dataclass(self):
        """Packet has __dataclass_fields__."""
        assert hasattr(Packet, "__dataclass_fields__")

    def test_two_packets_have_independent_routes(self):
        """Two Packet instances do not share the same route list."""
        p1 = Packet(packet_id=1, origin_node_id=1, num_vehicles=1, departure_tick=0)
        p2 = Packet(packet_id=2, origin_node_id=2, num_vehicles=1, departure_tick=0)
        p1.route.append(99)
        assert 99 not in p2.route

    def test_no_pydantic_in_data_module(self):
        """data.py must not import pydantic."""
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
    """TickSnapshot dataclass construction."""

    def test_tick_snapshot_constructs(self):
        """TickSnapshot(tick=0, ...) constructs without error."""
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
        """TickSnapshot has __dataclass_fields__."""
        assert hasattr(TickSnapshot, "__dataclass_fields__")


class TestSimulationResult:
    """SimulationResult dataclass construction and defaults."""

    def test_simulation_result_constructs(self):
        """SimulationResult with all defaults constructs without error."""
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
        """SimulationResult.snapshots is a list (can append TickSnapshot)."""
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
        """Two SimulationResult instances do not share the same snapshots list."""
        r1 = SimulationResult()
        r2 = SimulationResult()
        snap = TickSnapshot(tick=0, waiting=1, at_node=0, in_transit=0, in_queue=0, evacuated=0, trapped=0)
        r1.snapshots.append(snap)
        assert len(r2.snapshots) == 0
