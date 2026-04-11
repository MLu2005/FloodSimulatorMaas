from __future__ import annotations

from dataclasses import dataclass, field


EdgeKey = tuple[int, int, int]


@dataclass
class EdgeIdentityRegistry:
    """
    Maintain stable visualization edge IDs for replay artifacts.

    Canonical edges keep their existing `edge_id` values.
    Edges introduced later without `edge_id` receive synthetic negative IDs.
    """

    _edge_key_to_id: dict[EdgeKey, int] = field(default_factory=dict)
    _used_ids: set[int] = field(default_factory=set)
    _next_synthetic_id: int = -1

    def ensure_graph(self, graph) -> None:
        for u, v, key, attrs in sorted(
            graph.edges(keys=True, data=True),
            key=lambda edge: (int(edge[0]), int(edge[1]), int(edge[2])),
        ):
            edge_key = (int(u), int(v), int(key))
            if edge_key in self._edge_key_to_id:
                continue

            edge_id = attrs.get("edge_id")
            if edge_id is not None:
                resolved_id = int(edge_id)
                if resolved_id in self._used_ids:
                    raise ValueError(f"Duplicate visualization edge ID detected: {resolved_id}")
            else:
                resolved_id = self._allocate_synthetic_id()

            self._edge_key_to_id[edge_key] = resolved_id
            self._used_ids.add(resolved_id)

    def get_edge_id(self, edge_key: EdgeKey) -> int:
        return self._edge_key_to_id[edge_key]

    @property
    def edge_key_to_id(self) -> dict[EdgeKey, int]:
        return dict(self._edge_key_to_id)

    def _allocate_synthetic_id(self) -> int:
        while self._next_synthetic_id in self._used_ids:
            self._next_synthetic_id -= 1

        resolved_id = self._next_synthetic_id
        self._next_synthetic_id -= 1
        return resolved_id
