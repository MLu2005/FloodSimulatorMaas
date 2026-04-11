from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ReplayBundle:
    root_dir: Path
    manifest: dict[str, Any]

    @classmethod
    def load(cls, bundle_dir: str | Path) -> "ReplayBundle":
        bundle_dir = Path(bundle_dir)
        manifest_path = bundle_dir / "manifest.json"
        with manifest_path.open("r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        return cls(root_dir=bundle_dir, manifest=manifest)

    @property
    def scenario_id(self) -> str:
        return str(self.manifest["scenario_id"])

    @property
    def artifacts(self) -> dict[str, str]:
        return dict(self.manifest["artifacts"])

    @property
    def capabilities(self) -> dict[str, bool]:
        return dict(self.manifest["capabilities"])

    def artifact_path(self, artifact_name: str) -> Path:
        relative_path = self.artifacts[artifact_name]
        return self.root_dir / relative_path

    def load_artifact(self, artifact_name: str) -> Any:
        artifact_path = self.artifact_path(artifact_name)
        with artifact_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def load_network_nodes(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("network_nodes"))

    def load_network_edges(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("network_edges"))

    def load_tick_metrics(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("tick_metrics"))

    def load_timeline_events(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("timeline_events"))

    def load_edge_state_frames(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("edge_state_frames"))

    def load_packet_state_frames(self) -> list[dict[str, Any]]:
        return list(self.load_artifact("packet_state_frames"))

    def index_frames_by_tick(self, artifact_name: str) -> dict[int, list[dict[str, Any]]]:
        indexed: dict[int, list[dict[str, Any]]] = {}
        for record in self.load_artifact(artifact_name):
            tick = int(record["tick"])
            indexed.setdefault(tick, []).append(record)
        return indexed
