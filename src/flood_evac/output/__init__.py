"""
Persistence layer for simulation results.

Writes SimulationResult to disk as CSV/JSON files, with cache on rerun logic
so repeated runs with identical configs skip the engine entirely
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
