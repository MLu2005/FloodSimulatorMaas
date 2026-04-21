from __future__ import annotations

from flood_evac.risk_models.model2_placeholder.model import run_model


def main() -> None:
    result = run_model()
    print(f"[OK] {result.model_name}: wrote {result.num_edges} edges to {result.output_path}")


if __name__ == "__main__":
    main()

