from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def build_run_metadata(model_name: str) -> dict[str, str]:
    """Build lightweight metadata for risk-model outputs."""
    return {
        "model_name": model_name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def hash_config(payload: dict[str, Any]) -> str:
    normalized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
