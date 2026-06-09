"""
The Router Factory

Contributor: Michael - routing factory integration for static, adaptive, and
congestion-aware routing variants.

This wires up the right routing policy based on the `RoutingConfig`
It just maps the requested strategy (like 'static' or 'adaptive') to the actual 
router class and hands it the parameters it needs

Note: `tick_duration_sec` gets passed through from the main simulation config 
because the congestion-aware router needs it to figure out flow capacities per tick
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from flood_evac.routing.policy import RoutingPolicy
from flood_evac.routing.static import StaticRouter
from flood_evac.routing.adaptive import AdaptiveRouter
from flood_evac.routing.congestion import CongestionAwareRouter
from flood_evac.routing.suboptimal import KShortestPathRouter


if TYPE_CHECKING:
    from flood_evac.config.models import RoutingConfig


# contributor: Omar
def build_router(
    config: "RoutingConfig",
    tick_duration_sec: float = 5.0,
) -> RoutingPolicy:
    """
    Spin up the correct routing policy based on what the user asked for in the config

    Args:
        config: The routing part of the scenario YAML that tells us which strategy to use
        tick_duration_sec: How long a tick is (the congestion-aware router needs this)

    Returns:
        A ready-to-use RoutingPolicy object

    Raises:
        ValueError: If someone typos the strategy name in the YAML
    """
    if config.strategy == "static":
        return StaticRouter()
    elif config.strategy == "adaptive":
        return AdaptiveRouter(reroute_interval=config.reroute_interval)
    elif config.strategy == "congestion_aware":
        return CongestionAwareRouter(
            reroute_interval=config.reroute_interval,
            congestion_weight=config.congestion_weight,
            tick_duration_sec=tick_duration_sec,
        )
# Written by Alexander
    elif config.strategy == "suboptimal":
        return KShortestPathRouter(k_paths=config.k_paths)
 # End of Written by Alexander
    else:
        raise ValueError(f"Unknown routing strategy: {config.strategy!r}")
