"""
Public API for the flood_evac.network package.

Re-exports CanonicalNetwork, NetworkLoadError, EdgeState, and NetworkState
for use by downstream simulation phases (RoutingPolicy, MovementEngine, etc.).
"""
from flood_evac.network.loader import CanonicalNetwork, NetworkLoadError
from flood_evac.network.state import EdgeState, NetworkState

__all__ = ["CanonicalNetwork", "NetworkLoadError", "EdgeState", "NetworkState"]
