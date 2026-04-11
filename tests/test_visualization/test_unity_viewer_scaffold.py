from __future__ import annotations

from pathlib import Path


def test_unity_viewer_scaffold_contains_bootstrap_and_contracts() -> None:
    root = Path("src/flood_evac/visualization/unity_viewer")

    expected_paths = [
        root / "README.md",
        root / "Assets" / "Scripts" / "Bootstrap" / "PresentationBootstrap.cs",
        root / "Assets" / "Scripts" / "Contracts" / "PresentationContracts.cs",
        root / "Assets" / "Scripts" / "Contracts" / "SceneContracts.cs",
        root / "Assets" / "Scripts" / "Contracts" / "ReplayContracts.cs",
        root / "Assets" / "Scripts" / "Runtime" / "JsonFileLoader.cs",
        root / "Assets" / "Scripts" / "Runtime" / "PresentationDebugPreview.cs",
        root / "Assets" / "Scripts" / "Runtime" / "PresentationPathResolver.cs",
    ]

    for path in expected_paths:
        assert path.exists(), f"missing Unity scaffold file: {path}"


def test_unity_bootstrap_mentions_presentation_manifest_entrypoint() -> None:
    bootstrap_path = Path(
        "src/flood_evac/visualization/unity_viewer/Assets/Scripts/Bootstrap/PresentationBootstrap.cs"
    )
    bootstrap_source = bootstrap_path.read_text(encoding="utf-8")

    assert "presentationManifestPath" in bootstrap_source
    assert "presentationManifestFileName" in bootstrap_source
    assert "buildDebugPreview" in bootstrap_source
    assert "PresentationManifestDto" in bootstrap_source
    assert "SceneRoadBindingDto" in bootstrap_source
    assert "TimelineEventDto" in bootstrap_source
