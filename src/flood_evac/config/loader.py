"""
This is  the YAML scenario file loader for the flood evacuation simulation engine

ScenarioLoader is the sole entry point for reading scenario YAML files
It handles YAML parsing, Pydantic validation, path resolution, and error
wrapping so that all failure modes surface as ScenarioConfigError

TODO (for later): schema version migration — the version field is present and
validated but migration logic (transforming an old dict to match the current
schema) is not yet implemented. Future: detect version mismatch and transform
dict before model_validate
"""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from flood_evac.config.models import ScenarioConfig, ScenarioConfigError


# writer: Omar
def _find_project_root(start: Path) -> Path:
    """Walk up from `start` looking for pyproject.toml; return that directory.

    If pyproject.toml is not found anywhere in the hierarchy, return the
    current working directory as a fallback.

    Args:
        start: A Path to begin the upward search from (typically the
               resolved parent of the scenario YAML file).

    Returns:
        The directory containing pyproject.toml, or Path.cwd() as fallback.
    """
    current = start.resolve()
    # Walk upward through all parents (including start itself)
    for directory in [current, *current.parents]:
        if (directory / "pyproject.toml").exists():
            return directory
    return Path.cwd()


class ScenarioLoader:
    """Loads and validates scenario YAML files into ScenarioConfig objects

    This class is the sole entry point for reading scenario files. It handles:
      - YAML parsing (via yaml.safe_load)
      - Pydantic validation (via ScenarioConfig.model_validate)
      - Path resolution (relative paths in YAML -> absolute path strings)
      - Error wrapping (all failure modes -> ScenarioConfigError with field detail)

    Usage:
        config = ScenarioLoader.load(Path("scenarios/my_scenario.yaml"))
        config = ScenarioLoader.load(
            Path("scenarios/my_scenario.yaml"),
            project_root=Path("/custom/root"),
        )

    TODO (for later): schema version migration (version field present but migration
    logic is not implemented; future: detect version mismatch and transform
    dict before model_validate)
    """

    @staticmethod
    # writer: Omar
    def load(path: Path, project_root: Path | None = None) -> ScenarioConfig:
        """Load, validate, and return a ScenarioConfig from a YAML file

        Args:
            path: Path to the scenario YAML file (absolute or relative to cwd).
            project_root: Override the project root used for resolving relative
                paths inside the YAML. If None, the root is auto-detected by
                walking up from `path` looking for pyproject.toml

        Returns:
            A fully validated ScenarioConfig with network.edges_path and
            network.nodes_path resolved to absolute path strings

        Raises:
            ScenarioConfigError: For any failure — file not found, YAML parse
                error, empty file, Pydantic validation error, or unknown fields
                The error message names the specific field(s) that caused the
                failure so a researcher can fix their YAML without reading source
        """
        path = Path(path)

        # 1. Resolve project root
        if project_root is None:
            project_root = _find_project_root(path.resolve().parent)

        # 2. Read and parse YAML
        try:
            with open(path, "r") as f:
                raw = yaml.safe_load(f)
        except FileNotFoundError:
            raise ScenarioConfigError(
                f"Scenario file not found: {path}"
            ) from None
        except yaml.YAMLError as exc:
            raise ScenarioConfigError(
                f"YAML parse error in {path}: {exc}"
            ) from exc

        if raw is None:
            raise ScenarioConfigError(f"Scenario file is empty: {path}")

        # 3. Validate with Pydantic
        try:
            config = ScenarioConfig.model_validate(raw)
        except ValidationError as exc:
            lines = [f"Scenario config validation failed ({path}):"]
            for err in exc.errors():
                loc = " -> ".join(str(x) for x in err["loc"])
                lines.append(f"  {loc}: {err['msg']} (got {err['input']!r})")
            raise ScenarioConfigError("\n".join(lines)) from exc

        # 4. Resolve relative network paths to absolute strings
        resolved_edges = str((project_root / config.network.edges_path).resolve())
        resolved_nodes = str((project_root / config.network.nodes_path).resolve())
        config = config.model_copy(
            update={
                "network": config.network.model_copy(
                    update={
                        "edges_path": resolved_edges,
                        "nodes_path": resolved_nodes,
                    }
                )
            }
        )

        return config
