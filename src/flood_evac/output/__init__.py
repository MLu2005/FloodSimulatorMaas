"""Phase 14: Result persistence layer for the flood evacuation simulation engine.

Owns CSV/JSON serialization of SimulationResult to disk, cache-on-rerun logic,
and atomic writes. Stdlib-only — no pandas. See .planning/phases/14-result-persistence/.
"""
from flood_evac.output.csv_writer import (
    SCHEMA_VERSION,
    compute_cache_key,
    run_or_load,
    write_run_to_csv,
    load_run_from_csv,
    append_index_row,
    load_index,
)

__all__ = [
    "SCHEMA_VERSION",
    "compute_cache_key",
    "run_or_load",
    "write_run_to_csv",
    "load_run_from_csv",
    "append_index_row",
    "load_index",
]
