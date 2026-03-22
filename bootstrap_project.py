from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]

    directories = [
        project_root / "src" / "flood_evac",
        project_root / "configs",
        project_root / "data" / "raw",
        project_root / "data" / "processed",
        project_root / "docs",
        project_root / "notebooks",
        project_root / "tests",
        ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
        print(f"[OK] ensured: {directory}")


if __name__ == "__main__":
    main()