from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from .models import Scheme


def _scheme_dir() -> Path:
    configured = os.getenv("SCHEME_DATA_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / "data" / "schemes"


@lru_cache(maxsize=1)
def load_schemes() -> list[Scheme]:
    schemes: list[Scheme] = []
    for path in sorted(_scheme_dir().glob("*.json")):
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        records = payload if isinstance(payload, list) else [payload]
        schemes.extend(Scheme.model_validate(record) for record in records)
    return schemes


def get_scheme(scheme_id: str) -> Scheme | None:
    return next((scheme for scheme in load_schemes() if scheme.id == scheme_id), None)
