"""
Tests for CFG-01: YAML config loader behaviour.

Tests validate ScenarioLoader.load() — the sole public entry point for
reading scenario YAML files into typed ScenarioConfig objects.
"""
import textwrap
from pathlib import Path

import pytest
import yaml

from flood_evac.config.loader import ScenarioLoader
from flood_evac.config.models import ScenarioConfig, ScenarioConfigError


# ---------------------------------------------------------------------------
# Helpers to build minimal valid YAML strings
# ---------------------------------------------------------------------------

_MINIMAL_YAML = textwrap.dedent("""\
    version: 1
    network:
      edges_path: "data/processed/canonical_edges.parquet"
      nodes_path: "data/processed/canonical_nodes.parquet"
      exit_node_ids:
        - 1
        - 2
    demand:
      entries:
        - origin_node_id: 3
          num_vehicles: 10
          departure_tick: 0
""")


class TestValidLoading:
    """Verify loader correctly parses valid YAML files."""

    def test_valid_yaml_loads(self, tmp_yaml_file):
        """ScenarioLoader.load on valid YAML returns ScenarioConfig without error."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert isinstance(config, ScenarioConfig)

    def test_version_correct(self, tmp_yaml_file):
        """Loaded config has version=1."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert config.version == 1

    def test_optional_sections_present(self, tmp_yaml_file):
        """Config returned from minimal YAML has hazard, routing, simulation (never None)."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert config.hazard is not None
        assert config.routing is not None
        assert config.simulation is not None

    def test_static_method_no_instance(self, tmp_yaml_file):
        """ScenarioLoader.load is callable without instantiation."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        # Must not raise AttributeError or TypeError
        config = ScenarioLoader.load(path)
        assert config is not None


class TestLoaderErrorHandling:
    """Verify loader raises ScenarioConfigError for invalid inputs."""

    def test_missing_required_field(self, tmp_yaml_file):
        """YAML missing network.edges_path raises ScenarioConfigError naming the field."""
        broken = textwrap.dedent("""\
            version: 1
            network:
              nodes_path: "data/processed/canonical_nodes.parquet"
              exit_node_ids: [1, 2]
            demand:
              entries:
                - origin_node_id: 3
                  num_vehicles: 10
                  departure_tick: 0
        """)
        path = tmp_yaml_file(broken)
        with pytest.raises(ScenarioConfigError) as exc_info:
            ScenarioLoader.load(path)
        msg = str(exc_info.value)
        # Error message should name the missing field
        assert "edges_path" in msg or "network" in msg

    def test_wrong_type_raises_detail(self, tmp_yaml_file):
        """YAML with tick_duration_sec=0 (invalid; must be > 0) raises ScenarioConfigError
        containing the field name in the message."""
        broken = textwrap.dedent("""\
            version: 1
            network:
              edges_path: "data/processed/canonical_edges.parquet"
              nodes_path: "data/processed/canonical_nodes.parquet"
              exit_node_ids: [1]
            demand:
              entries:
                - origin_node_id: 3
                  num_vehicles: 10
                  departure_tick: 0
            simulation:
              tick_duration_sec: 0
              max_ticks: 3600
        """)
        path = tmp_yaml_file(broken)
        with pytest.raises(ScenarioConfigError) as exc_info:
            ScenarioLoader.load(path)
        msg = str(exc_info.value)
        assert "tick_duration_sec" in msg

    def test_extra_field_forbidden(self, tmp_yaml_file):
        """YAML with unknown top-level key raises ScenarioConfigError (extra=forbid)."""
        broken = textwrap.dedent("""\
            version: 1
            network:
              edges_path: "data/processed/canonical_edges.parquet"
              nodes_path: "data/processed/canonical_nodes.parquet"
              exit_node_ids: [1]
            demand:
              entries:
                - origin_node_id: 3
                  num_vehicles: 10
                  departure_tick: 0
            unknown_field: "should be rejected"
        """)
        path = tmp_yaml_file(broken)
        with pytest.raises(ScenarioConfigError):
            ScenarioLoader.load(path)

    def test_file_not_found(self):
        """ScenarioLoader.load on nonexistent path raises ScenarioConfigError (not FileNotFoundError)."""
        with pytest.raises(ScenarioConfigError):
            ScenarioLoader.load(Path("/nonexistent/does_not_exist.yaml"))

    def test_file_not_found_is_not_raw_os_error(self):
        """ScenarioConfigError is raised — not bare FileNotFoundError — for missing file."""
        try:
            ScenarioLoader.load(Path("/nonexistent/does_not_exist.yaml"))
            assert False, "Expected ScenarioConfigError"
        except ScenarioConfigError:
            pass  # correct
        except FileNotFoundError:
            pytest.fail("Got FileNotFoundError instead of ScenarioConfigError")

    def test_malformed_yaml_raises_scenario_error(self, tmp_yaml_file):
        """Malformed YAML raises ScenarioConfigError (not yaml.YAMLError)."""
        malformed = "version: 1\n  bad_indent: [\nno_close"
        path = tmp_yaml_file(malformed)
        try:
            ScenarioLoader.load(path)
            assert False, "Expected ScenarioConfigError"
        except ScenarioConfigError:
            pass  # correct
        except yaml.YAMLError:
            pytest.fail("Got raw yaml.YAMLError instead of ScenarioConfigError")

    def test_empty_file_raises_scenario_error(self, tmp_yaml_file):
        """Empty YAML file raises ScenarioConfigError."""
        path = tmp_yaml_file("")
        with pytest.raises(ScenarioConfigError):
            ScenarioLoader.load(path)


class TestPathResolution:
    """Verify loader resolves relative paths to absolute."""

    def test_edges_path_resolved_to_absolute(self, tmp_yaml_file):
        """Returned config has network.edges_path as an absolute path string."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert config.network.edges_path.startswith("/"), (
            f"edges_path should be absolute, got: {config.network.edges_path!r}"
        )

    def test_nodes_path_resolved_to_absolute(self, tmp_yaml_file):
        """Returned config has network.nodes_path as an absolute path string."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert config.network.nodes_path.startswith("/"), (
            f"nodes_path should be absolute, got: {config.network.nodes_path!r}"
        )

    def test_paths_are_strings(self, tmp_yaml_file):
        """network.edges_path and nodes_path are str (not Path objects)."""
        path = tmp_yaml_file(_MINIMAL_YAML)
        config = ScenarioLoader.load(path)
        assert isinstance(config.network.edges_path, str)
        assert isinstance(config.network.nodes_path, str)
