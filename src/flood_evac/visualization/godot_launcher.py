from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from flood_evac.visualization.native.prepare import prepare_native_scene_from_bundle


def get_godot_project_dir() -> Path:
    return Path(__file__).resolve().parent / "godot_viewer"


def ensure_native_scene(bundle_dir: str | Path) -> Path:
    bundle_dir = Path(bundle_dir)
    native_scene_path = bundle_dir / "native_scene.json"
    if native_scene_path.exists():
        return native_scene_path
    return prepare_native_scene_from_bundle(bundle_dir)


def build_godot_viewer_command(
    bundle_dir: str | Path,
    *,
    headless: bool = False,
    quit_after: int | None = None,
    godot_executable: str | None = None,
) -> list[str]:
    bundle_dir = Path(bundle_dir).resolve()
    ensure_native_scene(bundle_dir)

    godot_executable = godot_executable or shutil.which("godot")
    if not godot_executable:
        raise FileNotFoundError("Could not find `godot` on PATH.")

    command = [
        godot_executable,
        "--path",
        str(get_godot_project_dir()),
    ]
    if headless:
        command.append("--headless")
    if quit_after is not None:
        command.extend(["--quit-after", str(quit_after)])
    command.extend(["--", "--bundle", str(bundle_dir)])
    return command


def launch_godot_viewer(
    bundle_dir: str | Path,
    *,
    headless: bool = False,
    quit_after: int | None = None,
    wait: bool = True,
    godot_executable: str | None = None,
) -> subprocess.Popen[str] | subprocess.CompletedProcess[str]:
    command = build_godot_viewer_command(
        bundle_dir,
        headless=headless,
        quit_after=quit_after,
        godot_executable=godot_executable,
    )
    if wait:
        return subprocess.run(command, check=True, text=True, capture_output=False)
    return subprocess.Popen(command, text=True)
