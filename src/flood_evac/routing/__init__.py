"""
Routing layer for the flood evacuation simulation engine. 

Contributor: Michael - local-knowledge, information-aware, adaptive, and
congestion-aware routing exports.

Public API:
    RoutingPolicy         — Structural Protocol (RTE-01)
    StaticRouter          — Route once, never reroutes (RTE-02)
    AdaptiveRouter        — Reroutes on blockage or interval (RTE-03)
    CongestionAwareRouter — Queue-delay weighted routing (RTE-04)
    KShortestPathRouter   — K-shortest paths with behavioral bias (RTE-05)
    build_router          — Factory from RoutingConfig
"""
from flood_evac.routing.policy import RoutingPolicy
from flood_evac.routing.static import StaticRouter
from flood_evac.routing.adaptive import AdaptiveRouter
from flood_evac.routing.congestion import CongestionAwareRouter
from flood_evac.routing.suboptimal import KShortestPathRouter
from flood_evac.routing.factory import build_router

__all__ = [
    "RoutingPolicy",
    "StaticRouter",
    "AdaptiveRouter",
    "CongestionAwareRouter",
    "KShortestPathRouter",
    "build_router",
]
