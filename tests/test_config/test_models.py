
#Tests for CFG-02: Pydantic data models and constraint validation
#Tests verify ScenarioConfig hierarchy, constraint validation, and ImpactType enum

import pytest

try:
    from flood_evac.config.models import (
        ScenarioConfig,
        NetworkConfig,
        DemandConfig,
        DemandEntry,
        HazardConfig,
        FloodEvent,
        GeneratedDemandConfig,
        ImpactType,
        OutputConfig,
        RoutingConfig,
        SimulationConfig,
    )
    from pydantic import ValidationError
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.config not yet implemented",
)


class TestScenarioConfigAttributes:
    #Verify ScenarioConfig exposes all typed attributes CFG-02

    def test_all_attributes_typed(self, valid_scenario_dict):
       #ScenarioConfig has typed network, demand, hazard, routing, simulation, seed atributes
        config = ScenarioConfig.model_validate(valid_scenario_dict)
        assert isinstance(config.network, NetworkConfig)
        assert isinstance(config.demand, DemandConfig)
        assert isinstance(config.hazard, HazardConfig)
        assert isinstance(config.routing, RoutingConfig)
        assert isinstance(config.simulation, SimulationConfig)
        assert isinstance(config.seed, int)


class TestOptionalDefaults:
    #Verify optional sections get sensible defaults otherwise

    def test_optional_sections_default(self, valid_scenario_dict):
        """ScenarioConfig from required-only dict has correct defaults:
        hazard.events=[], routing.strategy='static',
        simulation.tick_duration_sec=5.0, seed=42.
        """
        config = ScenarioConfig.model_validate(valid_scenario_dict)
        assert config.hazard.events == []
        assert config.routing.strategy == "static"
        assert config.simulation.tick_duration_sec == 5.0
        assert config.simulation.max_ticks == 3600
        assert config.output.write_godot is True
        assert config.output.godot_frame_interval == 1
        assert config.seed == 42


class TestTickDurationConstraints:
    #tick_duration_sec must be strictly positive

    def test_tick_duration_positive(self):
       #tick_duration_sec=0 raises ValidationError
        with pytest.raises(ValidationError):
            SimulationConfig(tick_duration_sec=0)

    def test_tick_duration_negative(self):
        #tick_duration_sec=-1 raises ValidationError
        with pytest.raises(ValidationError):
            SimulationConfig(tick_duration_sec=-1)


class TestFactorRangeConstraints:
    #factor fields must be in between 0 and 1

    def test_factor_range_too_high(self):
        #factor=1.1 raises ValidationError
        with pytest.raises(ValidationError):
            FloodEvent(edge_id=0, tick=0, impact="closed", factor=1.1)

    def test_factor_range_too_low(self):
        #factor=-0.1 raises ValidationError
        with pytest.raises(ValidationError):
            FloodEvent(edge_id=0, tick=0, impact="closed", factor=-0.1)


class TestFloodImpact:
    #FLOOD impact carries a depth_m used to derive speed at runtime

    def test_flood_impact_accepts_depth(self):
        ev = FloodEvent(edge_id=5, tick=2, impact=ImpactType.FLOOD, factor=0.0, depth_m=0.4)
        assert ev.impact == ImpactType.FLOOD
        assert ev.depth_m == pytest.approx(0.4)

    def test_depth_default_zero(self):
        ev = FloodEvent(edge_id=5, tick=2, impact=ImpactType.CLOSED, factor=1.0)
        assert ev.depth_m == pytest.approx(0.0)

    def test_negative_depth_rejected(self):
        with pytest.raises(ValidationError):
            FloodEvent(edge_id=5, tick=2, impact=ImpactType.FLOOD, factor=0.0, depth_m=-0.1)


class TestDemandEntryConstraints:
    #Demand entry fields have minimum value constraints

    def test_num_vehicles_minimum(self):
        #num_vehicles=0 raises ValidationError
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=0, departure_tick=0)

    def test_departure_tick_non_negative(self):
        #departure_tick=-1 raises ValidationError
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=-1)


class TestGeneratedDemandConfig:
    def test_single_generated_block_is_coerced_to_list(self):
        config = DemandConfig.model_validate({
            "generated": {
                "mode": "weighted_nodes",
                "num_agents": 3,
                "origins": [
                    {"node_id": 1, "weight": 0.7},
                    {"node_id": 2, "weight": 0.3},
                ],
            }
        })

        assert len(config.generated) == 1
        assert config.generated[0].mode == "weighted_nodes"
        assert config.generated[0].num_vehicles_per_agent == 1

    def test_weighted_nodes_requires_origin(self):
        with pytest.raises(ValidationError):
            GeneratedDemandConfig(mode="weighted_nodes", num_agents=5)

    def test_spatial_random_default_candidate_mode(self):
        config = GeneratedDemandConfig(mode="spatial_random", num_agents=5)

        assert config.candidate_nodes == "all_non_exit_nodes"


class TestExtraFieldsForbidden:
   #Extra and or unknown fields should be rejected

    def test_extra_field_on_sub_model_forbidden(self):
        #Unknown key inside demand: section raises ValidationError
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0, typo_key="bad")


class TestBehaviorConfig:
    #Tests for BehaviorConfig model (CFG-01, CFG-02)

    def test_default_mode_homogeneous(self):
        #BehaviorConfig defaults to homogeneous mode
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig()
        assert b.mode == "homogeneous"

    def test_heterogeneous_mode_valid(self):
        #BehaviorConfig accepts heterogeneous mode
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig(mode="heterogeneous")
        assert b.mode == "heterogeneous"

    def test_compliance_rate_range(self):
        #compliance_rate outside normalized range raises ValidationError
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        with pytest.raises(ValidationError):
            BehaviorConfig(compliance_rate=1.5)
        with pytest.raises(ValidationError):
            BehaviorConfig(compliance_rate=-0.1)

    def test_information_access_range(self):
        #information_access outside normalized range raises validationError
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        with pytest.raises(ValidationError):
            BehaviorConfig(information_access=2.0)

    def test_bounded_knowledge_fields_validate_non_negative(self):
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig(known_exit_count_baseline=3, lookahead_edges_baseline=5)
        assert b.known_exit_count_baseline == 3
        assert b.lookahead_edges_baseline == 5
        with pytest.raises(ValidationError):
            BehaviorConfig(known_exit_count_baseline=-1)
        with pytest.raises(ValidationError):
            BehaviorConfig(lookahead_edges_baseline=-1)

    def test_route_discovery_fields_validate(self):
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig(
            route_discovery_mode="delayed_global",
            route_discovery_delay_ticks_baseline=4,
        )
        assert b.route_discovery_mode == "delayed_global"
        assert b.route_discovery_delay_ticks_baseline == 4
        with pytest.raises(ValidationError):
            BehaviorConfig(route_discovery_mode="telepathy")
        with pytest.raises(ValidationError):
            BehaviorConfig(route_discovery_delay_ticks_baseline=-1)


class TestRoutingCongestionAware:
        #Tests for congestion_aware routing strategy (CFG-01)

    def test_congestion_aware_strategy(self):
        #RoutingConfig accepts congestion_aware strategy
        from flood_evac.config.models import RoutingConfig
        r = RoutingConfig(strategy="congestion_aware")
        assert r.strategy == "congestion_aware"

    def test_congestion_weight_default(self):
        #congestion_weight defaults to 0.5
        from flood_evac.config.models import RoutingConfig
        r = RoutingConfig()
        assert r.congestion_weight == 0.5


class TestOutputConfig:
    def test_godot_frame_interval_must_be_positive(self):
        with pytest.raises(ValidationError):
            OutputConfig(godot_frame_interval=0)

    def test_output_config_accepts_disabling_godot(self):
        config = OutputConfig(write_godot=False, godot_frame_interval=5)

        assert config.write_godot is False
        assert config.godot_frame_interval == 5


class TestInterventionConfig:
    #Tests for InterventionConfig model (CFG-01)

    def test_default_empty_interventions(self):
        #InterventionConfig defaults to empty lists
        from flood_evac.config.models import InterventionConfig
        i = InterventionConfig()
        assert i.capacity_additions == []
        assert i.contraflow_edges == []
        assert i.closures == []


class TestStochasticHazardConfig:
    #Tests (CFG-01)

    def test_severity_range(self):
        #severity_level outside normalized range raises ValidationError
        from pydantic import ValidationError
        from flood_evac.config.models import StochasticHazardConfig
        with pytest.raises(ValidationError):
            StochasticHazardConfig(severity_level=1.5)

    def test_max_events_range(self):
        from pydantic import ValidationError
        from flood_evac.config.models import StochasticHazardConfig

        cfg = StochasticHazardConfig(severity_level=0.1, max_events=5)
        assert cfg.max_events == 5
        with pytest.raises(ValidationError):
            StochasticHazardConfig(severity_level=0.1, max_events=0)


class TestScenarioConfigExtended:
    #Tests for extended ScenarioConfig backward compatibility (CFG-02, CFG-03)

    def test_existing_yaml_still_loads(self):
        #Existing minimal config with only network+demand still loads 
        from flood_evac.config.models import ScenarioConfig
        c = ScenarioConfig.model_validate({
            "version": 1,
            "network": {"edges_path": "e", "nodes_path": "n", "exit_node_ids": [1]},
            "demand": {"entries": [{"origin_node_id": 1, "num_vehicles": 1, "departure_tick": 0}]}
        })
        assert c.behavior.mode == "homogeneous"
        assert c.interventions.contraflow_edges == []
        assert c.hazard.stochastic is None


def test_scenario_config_intervention_schedule():
    from flood_evac.config.models import ScenarioConfig
    import yaml
    
    raw_yaml = """
    network:
        edges_path: edges.parquet
        nodes_path: nodes.parquet
        exit_node_ids: [1, 2]
    demand:
        entries: []
    intervention_schedule:
        10:
            closures: [42]
        20:
            contraflow_edges: [99]
    """
    data = yaml.safe_load(raw_yaml)
    cfg = ScenarioConfig.model_validate(data)
    
    assert 10 in cfg.intervention_schedule
    assert len(cfg.intervention_schedule[10].closures) == 1
    assert cfg.intervention_schedule[10].closures[0] == 42
    assert 20 in cfg.intervention_schedule
    assert len(cfg.intervention_schedule[20].contraflow_edges) == 1
