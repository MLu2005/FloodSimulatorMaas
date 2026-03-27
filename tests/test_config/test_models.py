"""
Tests for CFG-02: Pydantic data models and constraint validation.

Tests verify ScenarioConfig hierarchy, constraint validation, and ImpactType enum.
"""
import pytest

try:
    from flood_evac.config.models import (
        ScenarioConfig,
        NetworkConfig,
        DemandConfig,
        DemandEntry,
        HazardConfig,
        FloodEvent,
        ImpactType,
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
    """Verify ScenarioConfig exposes all typed attributes (CFG-02)."""

    def test_all_attributes_typed(self, valid_scenario_dict):
        """ScenarioConfig has typed network, demand, hazard, routing, simulation, seed attrs."""
        config = ScenarioConfig.model_validate(valid_scenario_dict)
        assert isinstance(config.network, NetworkConfig)
        assert isinstance(config.demand, DemandConfig)
        assert isinstance(config.hazard, HazardConfig)
        assert isinstance(config.routing, RoutingConfig)
        assert isinstance(config.simulation, SimulationConfig)
        assert isinstance(config.seed, int)


class TestOptionalDefaults:
    """Verify optional sections get sensible defaults when omitted."""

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
        assert config.seed == 42


class TestTickDurationConstraints:
    """tick_duration_sec must be strictly positive."""

    def test_tick_duration_positive(self):
        """tick_duration_sec=0 raises ValidationError."""
        with pytest.raises(ValidationError):
            SimulationConfig(tick_duration_sec=0)

    def test_tick_duration_negative(self):
        """tick_duration_sec=-1 raises ValidationError."""
        with pytest.raises(ValidationError):
            SimulationConfig(tick_duration_sec=-1)


class TestFactorRangeConstraints:
    """Factor fields must be in [0.0, 1.0]."""

    def test_factor_range_too_high(self):
        """factor=1.1 raises ValidationError."""
        with pytest.raises(ValidationError):
            FloodEvent(edge_id=0, tick=0, impact="closed", factor=1.1)

    def test_factor_range_too_low(self):
        """factor=-0.1 raises ValidationError."""
        with pytest.raises(ValidationError):
            FloodEvent(edge_id=0, tick=0, impact="closed", factor=-0.1)


class TestDemandEntryConstraints:
    """Demand entry fields have minimum value constraints."""

    def test_num_vehicles_minimum(self):
        """num_vehicles=0 raises ValidationError."""
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=0, departure_tick=0)

    def test_departure_tick_non_negative(self):
        """departure_tick=-1 raises ValidationError."""
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=-1)


class TestExtraFieldsForbidden:
    """Extra/unknown fields should be rejected."""

    def test_extra_field_on_sub_model_forbidden(self):
        """Unknown key inside demand: section raises ValidationError."""
        with pytest.raises(ValidationError):
            DemandEntry(origin_node_id=1, num_vehicles=1, departure_tick=0, typo_key="bad")


class TestBehaviorConfig:
    """Tests for BehaviorConfig model (CFG-01, CFG-02)."""

    def test_default_mode_homogeneous(self):
        """BehaviorConfig defaults to homogeneous mode."""
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig()
        assert b.mode == "homogeneous"

    def test_heterogeneous_mode_valid(self):
        """BehaviorConfig accepts heterogeneous mode."""
        from flood_evac.config.models import BehaviorConfig
        b = BehaviorConfig(mode="heterogeneous")
        assert b.mode == "heterogeneous"

    def test_compliance_rate_range(self):
        """compliance_rate outside [0.0, 1.0] raises ValidationError."""
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        with pytest.raises(ValidationError):
            BehaviorConfig(compliance_rate=1.5)
        with pytest.raises(ValidationError):
            BehaviorConfig(compliance_rate=-0.1)

    def test_information_access_range(self):
        """information_access outside [0.0, 1.0] raises ValidationError."""
        from pydantic import ValidationError
        from flood_evac.config.models import BehaviorConfig
        with pytest.raises(ValidationError):
            BehaviorConfig(information_access=2.0)


class TestRoutingCongestionAware:
    """Tests for congestion_aware routing strategy (CFG-01)."""

    def test_congestion_aware_strategy(self):
        """RoutingConfig accepts congestion_aware strategy."""
        from flood_evac.config.models import RoutingConfig
        r = RoutingConfig(strategy="congestion_aware")
        assert r.strategy == "congestion_aware"

    def test_congestion_weight_default(self):
        """congestion_weight defaults to 0.5."""
        from flood_evac.config.models import RoutingConfig
        r = RoutingConfig()
        assert r.congestion_weight == 0.5


class TestInterventionConfig:
    """Tests for InterventionConfig model (CFG-01)."""

    def test_default_empty_interventions(self):
        """InterventionConfig defaults to empty lists."""
        from flood_evac.config.models import InterventionConfig
        i = InterventionConfig()
        assert i.capacity_additions == []
        assert i.contraflow_edges == []
        assert i.closures == []


class TestStochasticHazardConfig:
    """Tests for StochasticHazardConfig model (CFG-01)."""

    def test_severity_range(self):
        """severity_level outside [0.0, 1.0] raises ValidationError."""
        from pydantic import ValidationError
        from flood_evac.config.models import StochasticHazardConfig
        with pytest.raises(ValidationError):
            StochasticHazardConfig(severity_level=1.5)


class TestScenarioConfigExtended:
    """Tests for extended ScenarioConfig backward compatibility (CFG-02, CFG-03)."""

    def test_existing_yaml_still_loads(self):
        """Existing minimal config with only network+demand still loads (backward compat)."""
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
