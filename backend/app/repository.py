from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from .models import Scheme


COLLECTED_DIR = Path(__file__).resolve().parents[2] / "data" / "collected"


def _scheme_dir() -> Path:
    configured = os.getenv("SCHEME_DATA_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / "data" / "schemes"


@lru_cache(maxsize=1)
def load_schemes() -> list[Scheme]:
    schemes: list[Scheme] = []
    paths = sorted(_scheme_dir().glob("*.json"))
    # records gathered automatically (crawler/collect.py); INCLUDE_COLLECTED=0 shows only the reviewed catalog
    if os.getenv("INCLUDE_COLLECTED", "1") != "0" and not os.getenv("SCHEME_DATA_DIR"):
        paths += sorted(COLLECTED_DIR.glob("*.json"))
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        records = payload if isinstance(payload, list) else [payload]
        schemes.extend(Scheme.model_validate(record) for record in records)
    return _merge(schemes)


def _merge(schemes: list[Scheme]) -> list[Scheme]:
    """An automatically collected record fills in an unchecked placeholder with the same id; it never replaces
    a checked one."""
    collected = {s.id: s for s in schemes if s.confidence == "official_page"}
    merged = []
    for scheme in schemes:
        if scheme.confidence == "official_page":
            continue
        extra = collected.pop(scheme.id, None)
        if extra is not None and scheme.status.value != "verified":
            scheme = extra.model_copy(update={"relevance": scheme.relevance, "required_profile_fields": scheme.required_profile_fields})
        merged.append(scheme)
    return merged + list(collected.values())


def get_scheme(scheme_id: str) -> Scheme | None:
    return next((scheme for scheme in load_schemes() if scheme.id == scheme_id), None)
