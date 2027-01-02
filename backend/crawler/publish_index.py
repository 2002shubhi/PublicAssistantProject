"""Copy the local page index to data/published_index/, which goes into git so a hosted site can search it.

  python -m crawler.publish_index

Mobile numbers, personal email addresses and Aadhaar-like numbers are masked on the way.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.page_search import INDEX_PATH, SHIPPED_INDEX_PATH  # noqa: E402

PRIVATE = (
    re.compile(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)"),
    re.compile(r"[\w.+-]+@(?:gmail|yahoo|hotmail|outlook|rediffmail)\.[a-z.]+", re.I),
    re.compile(r"(?<!\d)\d{4} \d{4} \d{4}(?!\d)"),
)


def mask(text: str) -> str:
    for pattern in PRIVATE:
        text = pattern.sub("[removed]", text)
    return text


def main() -> int:
    rows = [json.loads(line) for line in INDEX_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    SHIPPED_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SHIPPED_INDEX_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            row = {**row, "title": mask(row.get("title", "")), "text": mask(row["text"])}
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(rows)} pages written to {SHIPPED_INDEX_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
