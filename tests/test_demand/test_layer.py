"""
Tests for DemandLayer: agent creation, lifecycle transitions, behavioral
heterogeneity, and mode toggle.
Covers DEM-01 (agent creation from config), DEM-02 (status transitions),
DEM-03 (heterogeneous behavioral properties), DEM-04 (homogeneous/heterogeneous modes).
"""
import pytest

try:
    from flood_evac.demand import DemandLayer, Agent, PacketStatus
    from flood_evac.config.models import DemandConfig, DemandEntry, BehaviorConfig
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.demand not yet implemented",
)


@pytest.fixture
def two_entry_config():
    """DemandConfig with two entries for use across multiple test classes."""
    return DemandConfig(entries=[
        DemandEntry(origin_node_id=101, num_vehicles=5, departure_tick=0),
        DemandEntry(origin_node_id=202, num_vehicles=10, departure_tick=5),
    ])


@pytest.fixture
def three_entry_config():
    """DemandConfig with three entries at different ticks."""
    return DemandConfig(entries=[
        DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
        DemandEntry(origin_node_id=2, num_vehicles=2, departure_tick=0),
        DemandEntry(origin_node_id=3, num_vehicles=3, departure_tick=5),
    ])


class TestAgentInit:
    """DEM-01, DEM-03: Agent creation from DemandConfig."""

    def test_agent_count_matches_entries(self):
        """DemandLayer with 3 entries produces exactly 3 agents via all_agents."""
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=2, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=3, num_vehicles=1, departure_tick=0),
        ])
        layer = DemandLayer(config)
        assert len(layer.all_agents) == 3

    def test_agent_fields_set_correctly(self, two_entry_config):
        """First agent fields match the first DemandEntry exactly."""
        layer = DemandLayer(two_entry_config)
        a = layer.all_agents[0]
        assert a.origin_node_id == 101
        assert a.num_vehicles == 5
        assert a.departure_tick == 0
        assert a.status == PacketStatus.WAITING
        assert a.current_node_id is None

    def test_agent_ids_are_sequential(self):
        """agent_ids are 0, 1, 2 for a 3-entry config (0-indexed)."""
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=2, num_vehicles=1, departure_tick=1),
            DemandEntry(origin_node_id=3, num_vehicles=1, departure_tick=2),
        ])
        layer = DemandLayer(config)
        ids = [a.agent_id for a in layer.all_agents]
        assert ids == [0, 1, 2]

    def test_grouped_vehicles_num_vehicles_preserved(self):
        """DemandEntry with num_vehicles=50 produces Agent with num_vehicles=50 (DEM-03)."""
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=42, num_vehicles=50, departure_tick=0),
        ])
        layer = DemandLayer(config)
        assert layer.all_agents[0].num_vehicles == 50

    def test_empty_demand_config_creates_no_agents(self):
        """DemandConfig(entries=[]) produces a layer with zero agents."""
        layer = DemandLayer(DemandConfig(entries=[]))
        assert len(layer.all_agents) == 0


class TestTickDepart:
    """DEM-01, DEM-02: tick_depart activates agents by their effective departure tick."""

    def test_tick_depart_activates_matching_agents(self, three_entry_config):
        """tick_depart(0) activates both entries at tick 0, returns list of length 2."""
        layer = DemandLayer(three_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 2

    def test_tick_depart_sets_status_to_at_node(self, two_entry_config):
        """Activated agent status is AT_NODE after tick_depart."""
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 1
        assert activated[0].status == PacketStatus.AT_NODE

    def test_tick_depart_sets_current_node_id(self, two_entry_config):
        """After tick_depart(0), current_node_id == origin_node_id."""
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        a = activated[0]
        assert a.current_node_id == a.origin_node_id

    def test_tick_depart_no_match_returns_empty_list(self, two_entry_config):
        """tick_depart on a tick with no departures returns an empty list."""
        layer = DemandLayer(two_entry_config)
        assert layer.tick_depart(999) == []

    def test_tick_depart_does_not_activate_other_ticks(self, three_entry_config):
        """tick_depart(0) leaves the tick=5 agent as WAITING."""
        layer = DemandLayer(three_entry_config)
        layer.tick_depart(0)
        waiting = [a for a in layer.all_agents if a.status == PacketStatus.WAITING]
        assert len(waiting) == 1
        assert waiting[0].departure_tick == 5

    def test_tick_depart_respects_departure_delay(self):
        """Agent with departure_tick=0 and departure_delay=3 activates at tick 3, not tick 0."""
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
        ])
        behavior = BehaviorConfig(mode="heterogeneous",
                                  departure_delay_distribution="none",
                                  departure_delay_max_ticks=0)
        layer = DemandLayer(config, behavior=behavior, seed=42)
        # Set departure_delay manually for this test
        layer.all_agents[0].departure_delay = 3
        assert layer.tick_depart(0) == []
        assert layer.tick_depart(3) != []
        assert layer.all_agents[0].status == PacketStatus.AT_NODE


class TestSetStatus:
    """DEM-02: set_status enforces valid state machine transitions."""

    def _make_agent_with_status(self, status: PacketStatus) -> "Agent":
        """Helper: build a minimal Agent with the given status."""
        a = Agent(
            agent_id=0,
            origin_node_id=1,
            num_vehicles=1,
            departure_tick=0,
            status=status,
            current_node_id=None,
        )
        return a

    def test_valid_transition_waiting_to_at_node(self):
        """WAITING -> AT_NODE is valid; no exception raised."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        assert a.status == PacketStatus.AT_NODE

    def test_valid_transition_at_node_to_in_transit(self):
        """AT_NODE -> IN_TRANSIT is valid; no exception raised."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert a.status == PacketStatus.IN_TRANSIT

    def test_valid_transition_in_transit_to_in_queue(self):
        """IN_TRANSIT -> IN_QUEUE is valid."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.IN_QUEUE)
        assert a.status == PacketStatus.IN_QUEUE

    def test_valid_transition_in_transit_to_evacuated(self):
        """IN_TRANSIT -> EVACUATED is valid."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.EVACUATED)
        assert a.status == PacketStatus.EVACUATED

    def test_valid_transition_in_queue_to_in_transit(self):
        """IN_QUEUE -> IN_TRANSIT is valid (queue cleared)."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.IN_QUEUE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert a.status == PacketStatus.IN_TRANSIT

    def test_valid_transition_to_trapped_from_waiting(self):
        """WAITING -> TRAPPED is valid (any non-terminal -> TRAPPED)."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.TRAPPED)
        assert a.status == PacketStatus.TRAPPED

    def test_invalid_transition_waiting_to_in_transit_raises(self):
        """WAITING -> IN_TRANSIT is invalid; raises ValueError."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        with pytest.raises(ValueError):
            layer.set_status(a, PacketStatus.IN_TRANSIT)

    def test_invalid_transition_error_message_contains_ids(self):
        """ValueError message references agent_id, old status, and new status names."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        with pytest.raises(ValueError) as exc_info:
            layer.set_status(a, PacketStatus.IN_TRANSIT)
        msg = str(exc_info.value)
        assert str(a.agent_id) in msg
        assert "WAITING" in msg
        assert "IN_TRANSIT" in msg

    def test_invalid_transition_evacuated_to_anything_raises(self):
        """EVACUATED is terminal; any further transition raises ValueError."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.EVACUATED)
        with pytest.raises(ValueError):
            layer.set_status(a, PacketStatus.AT_NODE)


class TestAllTerminal:
    """DEM-02: all_terminal() returns True only when all agents are EVACUATED or TRAPPED."""

    def _make_layer(self, n: int) -> "DemandLayer":
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        return DemandLayer(DemandConfig(entries=entries))

    def test_all_terminal_false_when_waiting_agents_remain(self):
        """One WAITING agent: all_terminal() is False."""
        layer = self._make_layer(1)
        assert layer.all_terminal() is False

    def test_all_terminal_true_when_all_evacuated(self):
        """All agents EVACUATED: all_terminal() is True."""
        layer = self._make_layer(2)
        for a in layer.all_agents:
            layer.set_status(a, PacketStatus.AT_NODE)
            layer.set_status(a, PacketStatus.IN_TRANSIT)
            layer.set_status(a, PacketStatus.EVACUATED)
        assert layer.all_terminal() is True

    def test_all_terminal_true_when_mix_evacuated_and_trapped(self):
        """EVACUATED + TRAPPED mix: all_terminal() is True."""
        layer = self._make_layer(2)
        a0, a1 = layer.all_agents
        layer.set_status(a0, PacketStatus.AT_NODE)
        layer.set_status(a0, PacketStatus.IN_TRANSIT)
        layer.set_status(a0, PacketStatus.EVACUATED)
        layer.set_status(a1, PacketStatus.TRAPPED)
        assert layer.all_terminal() is True

    def test_all_terminal_false_when_in_transit_agent_exists(self):
        """One IN_TRANSIT agent: all_terminal() is False."""
        layer = self._make_layer(1)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert layer.all_terminal() is False


class TestAgentsByStatus:
    """DEM-02: agents_by_status filters by one or more statuses."""

    def test_agents_by_status_single_status(self, three_entry_config):
        """Layer with 3 WAITING agents: agents_by_status(WAITING) returns all 3."""
        layer = DemandLayer(three_entry_config)
        result = layer.agents_by_status(PacketStatus.WAITING)
        assert len(result) == 3

    def test_agents_by_status_multiple_statuses(self, two_entry_config):
        """agents_by_status(WAITING, AT_NODE) returns union of both groups."""
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 1
        result = layer.agents_by_status(PacketStatus.WAITING, PacketStatus.AT_NODE)
        assert len(result) == 2

    def test_agents_by_status_empty_when_no_match(self, two_entry_config):
        """agents_by_status(EVACUATED) returns [] when no agents are evacuated."""
        layer = DemandLayer(two_entry_config)
        result = layer.agents_by_status(PacketStatus.EVACUATED)
        assert result == []


class TestBehavioralHeterogeneity:
    """DEM-03: Agent behavioral properties are assigned from BehaviorConfig."""

    def _make_n_agents(self, n: int, behavior: BehaviorConfig, seed: int = 42) -> list:
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        layer = DemandLayer(DemandConfig(entries=entries), behavior=behavior, seed=seed)
        return layer.all_agents

    def test_homogeneous_agents_have_uniform_compliance_rate(self):
        """Homogeneous mode: all 10 agents get compliance_rate == BehaviorConfig.compliance_rate."""
        behavior = BehaviorConfig(mode="homogeneous", compliance_rate=0.8)
        agents = self._make_n_agents(10, behavior)
        assert all(a.compliance_rate == 0.8 for a in agents)

    def test_homogeneous_agents_have_uniform_information_access(self):
        """Homogeneous mode: all agents get information_access == BehaviorConfig.information_access."""
        behavior = BehaviorConfig(mode="homogeneous", information_access=0.6)
        agents = self._make_n_agents(10, behavior)
        assert all(a.information_access == 0.6 for a in agents)

    def test_homogeneous_agents_have_uniform_rerouting_willingness(self):
        """Homogeneous mode: all agents get rerouting_willingness == BehaviorConfig.rerouting_willingness."""
        behavior = BehaviorConfig(mode="homogeneous", rerouting_willingness=0.5)
        agents = self._make_n_agents(10, behavior)
        assert all(a.rerouting_willingness == 0.5 for a in agents)

    def test_behavioral_floats_are_in_range(self):
        """All behavioral floats are in [0.0, 1.0] for heterogeneous mode."""
        behavior = BehaviorConfig(
            mode="heterogeneous",
            compliance_rate=0.7,
            information_access=0.6,
            rerouting_willingness=0.8,
        )
        agents = self._make_n_agents(50, behavior)
        for a in agents:
            assert 0.0 <= a.compliance_rate <= 1.0
            assert 0.0 <= a.information_access <= 1.0
            assert 0.0 <= a.rerouting_willingness <= 1.0

    def test_departure_delay_uniform_in_range(self):
        """Heterogeneous mode with uniform delay: all delays in [0, max_ticks]."""
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="uniform",
            departure_delay_max_ticks=10,
        )
        agents = self._make_n_agents(50, behavior)
        for a in agents:
            assert 0 <= a.departure_delay <= 10

    def test_departure_delay_normal_in_range(self):
        """Heterogeneous mode with normal delay: all delays clamped to [0, max_ticks]."""
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="normal",
            departure_delay_max_ticks=20,
        )
        agents = self._make_n_agents(50, behavior)
        for a in agents:
            assert 0 <= a.departure_delay <= 20

    def test_departure_delay_none_gives_zero(self):
        """Heterogeneous mode with distribution=none: all delays == 0."""
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="none",
            departure_delay_max_ticks=0,
        )
        agents = self._make_n_agents(10, behavior)
        assert all(a.departure_delay == 0 for a in agents)

    def test_same_seed_produces_same_properties(self):
        """Same seed produces identical behavioral property assignments (reproducibility)."""
        behavior = BehaviorConfig(
            mode="heterogeneous",
            compliance_rate=0.7,
            departure_delay_distribution="uniform",
            departure_delay_max_ticks=5,
        )
        agents_a = self._make_n_agents(10, behavior, seed=99)
        agents_b = self._make_n_agents(10, behavior, seed=99)
        rates_a = [a.compliance_rate for a in agents_a]
        rates_b = [a.compliance_rate for a in agents_b]
        assert rates_a == rates_b


class TestModeToggle:
    """DEM-04: Homogeneous vs Heterogeneous mode support."""

    def _make_layer(self, mode: str, n: int = 20, **kwargs) -> DemandLayer:
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        behavior = BehaviorConfig(mode=mode, **kwargs)
        return DemandLayer(DemandConfig(entries=entries), behavior=behavior, seed=42)

    def test_homogeneous_all_agents_identical_rates(self):
        """Homogeneous mode: all agents have identical compliance_rate."""
        layer = self._make_layer("homogeneous", compliance_rate=0.9)
        rates = {a.compliance_rate for a in layer.all_agents}
        assert len(rates) == 1
        assert 0.9 in rates

    def test_heterogeneous_agents_have_varying_rates(self):
        """Heterogeneous mode: agents have varying compliance_rate values (N=50)."""
        layer = self._make_layer("heterogeneous", n=50, compliance_rate=0.7)
        rates = {a.compliance_rate for a in layer.all_agents}
        assert len(rates) > 1, "Heterogeneous mode must produce varying compliance_rate values"

    def test_mode_default_is_homogeneous(self):
        """DemandLayer() with no behavior arg defaults to homogeneous mode (all properties at 1.0)."""
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        assert a.compliance_rate == 1.0
        assert a.information_access == 1.0
        assert a.rerouting_willingness == 1.0
        assert a.departure_delay == 0
