from __future__ import annotations

from pathlib import Path
import subprocess


def test_unity_setup_script_copies_scaffold_into_project(tmp_path) -> None:
    project_root = tmp_path / "unity_project"
    (project_root / "Assets").mkdir(parents=True)
    (project_root / "Packages").mkdir()
    (project_root / "ProjectSettings").mkdir()

    script_path = Path("src/flood_evac/visualization/unity_viewer/setup_unity_project.ps1").resolve()

    completed = subprocess.run(
        [
            "powershell",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script_path),
            "-ProjectRoot",
            str(project_root),
        ],
        check=True,
        text=True,
        capture_output=True,
    )

    assert "[OK] Unity project scaffold copied" in completed.stdout
    assert (project_root / "Assets" / "Scripts" / "Bootstrap" / "PresentationBootstrap.cs").exists()
    assert (project_root / "Assets" / "Scripts" / "Contracts" / "PresentationContracts.cs").exists()
    assert (project_root / "Assets" / "StreamingAssets" / "presentation_manifest_path.example.txt").exists()
