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
    #DemandConfig with two entries for use across multiple test classes
    return DemandConfig(entries=[
        DemandEntry(origin_node_id=101, num_vehicles=5, departure_tick=0),
        DemandEntry(origin_node_id=202, num_vehicles=10, departure_tick=5),
    ])


@pytest.fixture
def three_entry_config():
   #DemandConfig with three entries at different ticks
    return DemandConfig(entries=[
        DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
        DemandEntry(origin_node_id=2, num_vehicles=2, departure_tick=0),
        DemandEntry(origin_node_id=3, num_vehicles=3, departure_tick=5),
    ])


class TestAgentInit:
    #DEM-01, DEM-03: agent creation from DemandConfig
    def test_agent_count_matches_entries(self):
    
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=2, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=3, num_vehicles=1, departure_tick=0),
        ])
        layer = DemandLayer(config)
        assert len(layer.all_agents) == 3

    def test_agent_fields_set_correctly(self, two_entry_config):
        #First agent fields match the first DemandEntry exactly
        layer = DemandLayer(two_entry_config)
        a = layer.all_agents[0]
        assert a.origin_node_id == 101
        assert a.num_vehicles == 5
        assert a.departure_tick == 0
        assert a.status == PacketStatus.WAITING
        assert a.current_node_id is None

    def test_agent_ids_are_sequential(self):
       #sgent_ids are 0, 1, 2 for a 3-entry config 
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0),
            DemandEntry(origin_node_id=2, num_vehicles=1, departure_tick=1),
            DemandEntry(origin_node_id=3, num_vehicles=1, departure_tick=2),
        ])
        layer = DemandLayer(config)
        ids = [a.agent_id for a in layer.all_agents]
        assert ids == [0, 1, 2]

    def test_grouped_vehicles_num_vehicles_preserved(self):
        #DemandEntry with num_vehicles=50 produces Agent with num_vehicles=50 (DEM-03)
        config = DemandConfig(entries=[
            DemandEntry(origin_node_id=42, num_vehicles=50, departure_tick=0),
        ])
        layer = DemandLayer(config)
        assert layer.all_agents[0].num_vehicles == 50

    def test_empty_demand_config_creates_no_agents(self):
        layer = DemandLayer(DemandConfig(entries=[]))
        assert len(layer.all_agents) == 0


class TestGeneratedDemand:
    def test_weighted_nodes_generates_individual_agents(self):
        config = DemandConfig.model_validate({
            "generated": {
                "mode": "weighted_nodes",
                "num_agents": 12,
                "num_vehicles_per_agent": 1,
                "departure_tick": 3,
                "origins": [
                    {"node_id": 101, "weight": 0.5},
                    {"node_id": 202, "weight": 0.5},
                ],
            }
        })

        layer = DemandLayer(config, seed=10)
        agents = layer.all_agents

        assert len(agents) == 12
        assert {a.origin_node_id for a in agents}.issubset({101, 202})
        assert all(a.num_vehicles == 1 for a in agents)
        assert all(a.departure_tick == 3 for a in agents)

    def test_generated_demand_is_deterministic_for_same_seed(self):
        config = DemandConfig.model_validate({
            "generated": {
                "mode": "weighted_nodes",
                "num_agents": 20,
                "origins": [
                    {"node_id": 1, "weight": 0.2},
                    {"node_id": 2, "weight": 0.8},
                ],
            }
        })

        first = DemandLayer(config, seed=99).all_agents
        second = DemandLayer(config, seed=99).all_agents

        assert [a.origin_node_id for a in first] == [a.origin_node_id for a in second]

    def test_spatial_random_excludes_exit_nodes(self):
        config = DemandConfig.model_validate({
            "generated": {
                "mode": "spatial_random",
                "num_agents": 30,
                "candidate_nodes": "all_non_exit_nodes",
            }
        })

        layer = DemandLayer(
            config,
            seed=7,
            candidate_node_ids=[1, 2, 3],
            exit_node_ids=[3],
        )

        assert {a.origin_node_id for a in layer.all_agents}.issubset({1, 2})

    def test_spatial_random_accepts_explicit_candidate_nodes(self):
        config = DemandConfig.model_validate({
            "generated": {
                "mode": "spatial_random",
                "num_agents": 10,
                "candidate_nodes": [5, 6],
            }
        })

        layer = DemandLayer(config, seed=3)

        assert {a.origin_node_id for a in layer.all_agents}.issubset({5, 6})


class TestTickDepart:
    #DEM-01, DEM-02: tick_depart activates agents by their effective departure tick

    def test_tick_depart_activates_matching_agents(self, three_entry_config):
        #tick_depart(0) activates both entries at tick 0, returns list of length 2
        layer = DemandLayer(three_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 2

    def test_tick_depart_sets_status_to_at_node(self, two_entry_config):
        #activated agent status is AT_NODE after tick_depart
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 1
        assert activated[0].status == PacketStatus.AT_NODE

    def test_tick_depart_sets_current_node_id(self, two_entry_config):
        #after tick_depart(0), current_node_id == origin_node_id
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        a = activated[0]
        assert a.current_node_id == a.origin_node_id

    def test_tick_depart_no_match_returns_empty_list(self, two_entry_config):
        #tick_depart on a tick with no departures returns an empty list
        layer = DemandLayer(two_entry_config)
        assert layer.tick_depart(999) == []

    def test_tick_depart_does_not_activate_other_ticks(self, three_entry_config):
        #tick_depart(0) leaves the tick=5 agent as WAITING
        layer = DemandLayer(three_entry_config)
        layer.tick_depart(0)
        waiting = [a for a in layer.all_agents if a.status == PacketStatus.WAITING]
        assert len(waiting) == 1
        assert waiting[0].departure_tick == 5

    def test_tick_depart_respects_departure_delay(self):
        #agent with departure_tick=0 and departure_delay=3 activates at tick 3 not 0 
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
    #DEM-02: set_status enforces valid state machine transitions

    def _make_agent_with_status(self, status: PacketStatus) -> "Agent":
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
       #WAITING -> AT_NODE is valid; no exception raised
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        assert a.status == PacketStatus.AT_NODE

    def test_valid_transition_at_node_to_in_transit(self):
        #AT_NODE -> IN_TRANSIT is valid, no exception raised
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert a.status == PacketStatus.IN_TRANSIT

    def test_valid_transition_in_transit_to_in_queue(self):
        #IN_TRANSIT -> IN_QUEUE is valid
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.IN_QUEUE)
        assert a.status == PacketStatus.IN_QUEUE

    def test_valid_transition_in_transit_to_evacuated(self):
        #IN_TRANSIT -> EVACUATED is valid
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.EVACUATED)
        assert a.status == PacketStatus.EVACUATED

    def test_valid_transition_in_queue_to_in_transit(self):
        #IN_QUEUE -> IN_TRANSIT is valid, clear queue
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.IN_QUEUE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert a.status == PacketStatus.IN_TRANSIT

    def test_valid_transition_to_trapped_from_waiting(self):
        #WAITING -> TRAPPED is valid 
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.TRAPPED)
        assert a.status == PacketStatus.TRAPPED

    def test_invalid_transition_waiting_to_in_transit_raises(self):
        #WAITING -> IN_TRANSIT is invalid, ValueError
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        with pytest.raises(ValueError):
            layer.set_status(a, PacketStatus.IN_TRANSIT)

    def test_invalid_transition_error_message_contains_ids(self):
        #ValueError message references agent_id, old status, and new status names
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
        #EVACUATED is terminal, any further transition raises ValueError
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        layer.set_status(a, PacketStatus.EVACUATED)
        with pytest.raises(ValueError):
            layer.set_status(a, PacketStatus.AT_NODE)


class TestAllTerminal:
    #DEM-02: all_terminal() returns True only when all agents are either Evacuated or Trapped

    def _make_layer(self, n: int) -> "DemandLayer":
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        return DemandLayer(DemandConfig(entries=entries))

    def test_all_terminal_false_when_waiting_agents_remain(self):
        #one WAITING agent means all_terminal is false
        layer = self._make_layer(1)
        assert layer.all_terminal() is False

    def test_all_terminal_true_when_all_evacuated(self):
        #All agents EVACUATED all_rerminal true
        layer = self._make_layer(2)
        for a in layer.all_agents:
            layer.set_status(a, PacketStatus.AT_NODE)
            layer.set_status(a, PacketStatus.IN_TRANSIT)
            layer.set_status(a, PacketStatus.EVACUATED)
        assert layer.all_terminal() is True

    def test_all_terminal_true_when_mix_evacuated_and_trapped(self):
        #EVACUATED + TRAPPED mix means all_terminal is true
        layer = self._make_layer(2)
        a0, a1 = layer.all_agents
        layer.set_status(a0, PacketStatus.AT_NODE)
        layer.set_status(a0, PacketStatus.IN_TRANSIT)
        layer.set_status(a0, PacketStatus.EVACUATED)
        layer.set_status(a1, PacketStatus.TRAPPED)
        assert layer.all_terminal() is True

    def test_all_terminal_false_when_in_transit_agent_exists(self):
        #One IN_TRANSIT agent  all_terminal false
        layer = self._make_layer(1)
        a = layer.all_agents[0]
        layer.set_status(a, PacketStatus.AT_NODE)
        layer.set_status(a, PacketStatus.IN_TRANSIT)
        assert layer.all_terminal() is False


class TestAgentsByStatus:
    #DEM-02: agents_by_status filters by one or more status

    def test_agents_by_status_single_status(self, three_entry_config):
        #Layer with 3 WAITING agents: agents_by_status(WAITING) returns all 3 
        layer = DemandLayer(three_entry_config)
        result = layer.agents_by_status(PacketStatus.WAITING)
        assert len(result) == 3

    def test_agents_by_status_multiple_statuses(self, two_entry_config):
        #agents_by_status(WAITING, AT_NODE) returns union of the two groups
        layer = DemandLayer(two_entry_config)
        activated = layer.tick_depart(0)
        assert len(activated) == 1
        result = layer.agents_by_status(PacketStatus.WAITING, PacketStatus.AT_NODE)
        assert len(result) == 2

    def test_agents_by_status_empty_when_no_match(self, two_entry_config):
        #afents_by_status(EVACUATED) returns nothing when no agents are evacuated
        layer = DemandLayer(two_entry_config)
        result = layer.agents_by_status(PacketStatus.EVACUATED)
        assert result == []


class TestBehavioralHeterogeneity:
    #DEM-03: Agent behavioral properties are assigned from BehaviorConfig

    def _make_n_agents(self, n: int, behavior: BehaviorConfig, seed: int = 42) -> list:
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        layer = DemandLayer(DemandConfig(entries=entries), behavior=behavior, seed=seed)
        return layer.all_agents

    def test_homogeneous_agents_have_uniform_compliance_rate(self):
        #homogeneous mode: all 10 agents get compliance_rate == BehaviorConfig.compliance_rate
        behavior = BehaviorConfig(mode="homogeneous", compliance_rate=0.8)
        agents = self._make_n_agents(10, behavior)
        assert all(a.compliance_rate == 0.8 for a in agents)

    def test_homogeneous_agents_have_uniform_information_access(self):
        #homogeneous mode: all agents get information_access == BehaviorConfig.information_access
        behavior = BehaviorConfig(mode="homogeneous", information_access=0.6)
        agents = self._make_n_agents(10, behavior)
        assert all(a.information_access == 0.6 for a in agents)

    def test_homogeneous_agents_have_uniform_rerouting_willingness(self):
        #homogeneous mode: all agents get rerouting_willingness == BehaviorConfig.rerouting_willingness
        behavior = BehaviorConfig(mode="homogeneous", rerouting_willingness=0.5)
        agents = self._make_n_agents(10, behavior)
        assert all(a.rerouting_willingness == 0.5 for a in agents)

    def test_homogeneous_agents_get_bounded_knowledge_controls(self):
        behavior = BehaviorConfig(
            mode="homogeneous",
            known_exit_count_baseline=2,
            lookahead_edges_baseline=5,
            route_discovery_mode="delayed_global",
            route_discovery_delay_ticks_baseline=4,
        )
        agents = self._make_n_agents(10, behavior)
        assert all(a.known_exit_count == 2 for a in agents)
        assert all(a.lookahead_edges == 5 for a in agents)
        assert all(a.route_discovery_mode == "delayed_global" for a in agents)
        assert all(a.route_discovery_delay_ticks == 4 for a in agents)

    def test_behavioral_floats_are_in_range(self):
        #all behavioral floats are in noremalized range for heterogeneous mode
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
        #heterogeneous mode with uniform delay: all delays in [0, max_ticks]
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="uniform",
            departure_delay_max_ticks=10,
        )
        agents = self._make_n_agents(50, behavior)
        for a in agents:
            assert 0 <= a.departure_delay <= 10

    def test_departure_delay_normal_in_range(self):
        #heterogeneous mode with normal delay: all delays to [0, max_ticks]
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="normal",
            departure_delay_max_ticks=20,
        )
        agents = self._make_n_agents(50, behavior)
        for a in agents:
            assert 0 <= a.departure_delay <= 20

    def test_departure_delay_none_gives_zero(self):
        #heterogeneous mode with distribution=none: all delays == 0
        behavior = BehaviorConfig(
            mode="heterogeneous",
            departure_delay_distribution="none",
            departure_delay_max_ticks=0,
        )
        agents = self._make_n_agents(10, behavior)
        assert all(a.departure_delay == 0 for a in agents)

    def test_same_seed_produces_same_properties(self):
        #same seed produces identical behavioral property assignments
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
    #DEM-04: Homogeneous vs Heterogeneous mode support

    def _make_layer(self, mode: str, n: int = 20, **kwargs) -> DemandLayer:
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        behavior = BehaviorConfig(mode=mode, **kwargs)
        return DemandLayer(DemandConfig(entries=entries), behavior=behavior, seed=42)

    def test_homogeneous_all_agents_identical_rates(self):
        #homogeneous mode: all agents have identical compliance_rate
        layer = self._make_layer("homogeneous", compliance_rate=0.9)
        rates = {a.compliance_rate for a in layer.all_agents}
        assert len(rates) == 1
        assert 0.9 in rates

    def test_heterogeneous_agents_have_varying_rates(self):
        #heterogeneous mode: agents have varying compliance_rate values 
        layer = self._make_layer("heterogeneous", n=50, compliance_rate=0.7)
        rates = {a.compliance_rate for a in layer.all_agents}
        assert len(rates) > 1, "Heterogeneous mode must produce varying compliance_rate values"

    def test_mode_default_is_homogeneous(self):
       #DemandLayer() with no behavior arg defaults to homogeneous mode (all properties to 1)
        config = DemandConfig(entries=[DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0)])
        layer = DemandLayer(config)
        a = layer.all_agents[0]
        assert a.compliance_rate == 1.0
        assert a.information_access == 1.0
        assert a.rerouting_willingness == 1.0
        assert a.departure_delay == 0


class TestRealismAuditDemand:
    #audit 5.1 (staggered homogeneous departures), 5.3 (Beta trait mean),
    #5.4 (vehicle-type crossable depth)

    def _make_n_agents(self, n, behavior, seed=42):
        entries = [DemandEntry(origin_node_id=i, num_vehicles=1, departure_tick=0) for i in range(n)]
        layer = DemandLayer(DemandConfig(entries=entries), behavior=behavior, seed=seed)
        return layer.all_agents

    def test_homogeneous_departures_are_staggered(self):
        #5.1: homogeneous mode with a delay curve spreads departures over the
        #window, not one synchronized tick
        behavior = BehaviorConfig(
            mode="homogeneous",
            departure_delay_distribution="normal",
            departure_delay_max_ticks=20,
        )
        agents = self._make_n_agents(60, behavior)
        delays = {a.departure_delay for a in agents}
        assert len(delays) > 1, "homogeneous departures must be spread, not constant"
        for a in agents:
            assert 0 <= a.departure_delay <= 20

    def test_homogeneous_none_still_zero(self):
        #5.1: distribution=none keeps everyone at tick 0
        behavior = BehaviorConfig(mode="homogeneous", departure_delay_distribution="none")
        agents = self._make_n_agents(10, behavior)
        assert all(a.departure_delay == 0 for a in agents)

    def test_trait_mean_matches_baseline_no_pileup(self):
        #5.3: high baseline (0.8) must not pile at 1.0; realized mean ~ baseline
        behavior = BehaviorConfig(mode="heterogeneous", compliance_rate=0.8)
        agents = self._make_n_agents(400, behavior)
        vals = [a.compliance_rate for a in agents]
        mean = sum(vals) / len(vals)
        assert 0.72 <= mean <= 0.88, f"mean {mean} skewed from baseline 0.8"
        frac_at_one = sum(1 for v in vals if v >= 0.999) / len(vals)
        assert frac_at_one < 0.05, "too much mass piled at 1.0"

    def test_crossable_depth_keyed_to_vehicle_type(self):
        #5.4: trucks cross deeper than cars on average (depth keyed off type)
        behavior = BehaviorConfig(
            mode="heterogeneous",
            vehicle_type_distribution={"car": 1.0},
        )
        cars = self._make_n_agents(200, behavior, seed=1)
        behavior_t = BehaviorConfig(
            mode="heterogeneous",
            vehicle_type_distribution={"truck": 1.0},
        )
        trucks = self._make_n_agents(200, behavior_t, seed=1)
        car_mean = sum(a.max_flood_depth_crossable for a in cars) / len(cars)
        truck_mean = sum(a.max_flood_depth_crossable for a in trucks) / len(trucks)
        assert truck_mean > car_mean
        assert 0.25 <= car_mean <= 0.35   # ~0.3 table value
        assert 0.45 <= truck_mean <= 0.55  # ~0.5 table value
