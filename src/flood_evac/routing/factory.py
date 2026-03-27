"""
Router factory: builds RoutingPolicy instances from RoutingConfig.

Maps RoutingConfig.strategy to the concrete router class and passes through
relevant config parameters. tick_duration_sec comes from SimulationConfig
for CongestionAwareRouter capacity unit conversion.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from flood_evac.routing.policy import RoutingPolicy
from flood_evac.routing.static import StaticRouter
from flood_evac.routing.adaptive import AdaptiveRouter
from flood_evac.routing.congestion import CongestionAwareRouter

if TYPE_CHECKING:
    from flood_evac.config.models import RoutingConfig


def build_router(
    config: "RoutingConfig",
    tick_duration_sec: float = 5.0,
) -> RoutingPolicy:
    """Build and return the appropriate RoutingPolicy from configuration.

    Args:
        config: RoutingConfig from scenario YAML. Drives strategy selection.
        tick_duration_sec: Seconds per tick from SimulationConfig (needed by
                           CongestionAwareRouter for capacity unit conversion).

    Returns:
        Concrete RoutingPolicy implementation matching config.strategy.

    Raises:
        ValueError: If config.strategy is not a recognised value.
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
    else:
        raise ValueError(f"Unknown routing strategy: {config.strategy!r}")
