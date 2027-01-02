"""Tell visitors when a scheme's official page changed, or the record has not been re-checked for a long time."""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from .models import Scheme

HEALTH_PATH = Path(__file__).resolve().parents[2] / "data" / "sources" / "source_health.json"


def load_health(path: Path | None = None) -> dict:
    path = Path(path or HEALTH_PATH)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def freshness_warning(scheme: Scheme, health: dict | None = None, today: date | None = None) -> str | None:
    """'changed', 'stale' or None."""
    health = load_health() if health is None else health
    if any(health.get(source.url, {}).get("status") == "changed" for source in scheme.sources):
        return "changed"
    try:
        newest = max(date.fromisoformat(source.retrieved_at[:10]) for source in scheme.sources)
        limit = int(os.getenv("STALE_AFTER_DAYS", "90"))
    except ValueError:
        return None
    return "stale" if ((today or date.today()) - newest).days > limit else None
