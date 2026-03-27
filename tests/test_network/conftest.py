"""
Shared fixtures for the test_network test suite.

Provides a module-scoped CanonicalNetwork fixture that loads the real
Maastricht parquet files once per test session. The graph build is
idempotent and ~72ms, so module scope avoids repeated file I/O without
needing session-level state.
"""
from pathlib import Path

import pytest

try:
    from flood_evac.network.loader import CanonicalNetwork
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.network not yet implemented",
)

NODES_PATH = Path("data/core/nodes.parquet")
EDGES_PATH = Path("data/core/edges.parquet")


@pytest.fixture(scope="module")
def canonical_network():
    """Return a CanonicalNetwork loaded from canonical parquet files.

    Module-scoped because the graph build is idempotent and ~72ms --
    fast enough for a single load per test module, no need to repeat
    per test function.
    """
    return CanonicalNetwork(NODES_PATH, EDGES_PATH)
