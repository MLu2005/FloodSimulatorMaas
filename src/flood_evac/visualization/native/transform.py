from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class WorldTransformConfig:
    scale: float = 1.0
    center_scene: bool = True
    vertical_offset: float = 0.0


class WorldTransform:
    def __init__(self, *, min_x: float, max_x: float, min_y: float, max_y: float, config: WorldTransformConfig) -> None:
        self._config = config
        self._offset_x = (min_x + max_x) / 2.0 if config.center_scene else 0.0
        self._offset_y = (min_y + max_y) / 2.0 if config.center_scene else 0.0
        self._width = (max_x - min_x) * config.scale
        self._depth = (max_y - min_y) * config.scale

        min_world_x, _, min_world_z = self.to_world(min_x, min_y)
        max_world_x, _, max_world_z = self.to_world(max_x, max_y)
        self._bounds = {
            "min_x": min(min_world_x, max_world_x),
            "max_x": max(min_world_x, max_world_x),
            "min_z": min(min_world_z, max_world_z),
            "max_z": max(min_world_z, max_world_z),
            "width": self._width,
            "depth": self._depth,
        }

    @classmethod
    def from_projected_points(
        cls,
        points: list[tuple[float, float]],
        *,
        config: WorldTransformConfig | None = None,
    ) -> "WorldTransform":
        config = config or WorldTransformConfig()
        xs = [point[0] for point in points]
        ys = [point[1] for point in points]
        return cls(
            min_x=min(xs),
            max_x=max(xs),
            min_y=min(ys),
            max_y=max(ys),
            config=config,
        )

    @property
    def bounds(self) -> dict[str, float]:
        return dict(self._bounds)

    @property
    def config(self) -> WorldTransformConfig:
        return self._config

    def config_dict(self) -> dict[str, float | bool]:
        return asdict(self._config)

    def to_world(self, x: float, y: float) -> tuple[float, float, float]:
        world_x = (x - self._offset_x) * self._config.scale
        world_y = self._config.vertical_offset
        world_z = (y - self._offset_y) * self._config.scale
        return world_x, world_y, world_z
