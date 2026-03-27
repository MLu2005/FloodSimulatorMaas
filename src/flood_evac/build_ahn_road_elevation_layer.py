"""Backward-compatible entrypoint for the AHN4 DTM pipeline."""

from pathlib import Path
import sys

try:
    from flood_evac.ahn4.pipeline import main
except ModuleNotFoundError:
    project_src = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_src))
    from flood_evac.ahn4.pipeline import main


if __name__ == "__main__":
    main()
