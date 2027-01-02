"""Write every automatically produced Hindi line next to its English, for a Hindi reader to correct.

  python -m crawler.hindi_review      # writes docs/hindi_review.csv (opens in Excel or Google Sheets)
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.scheme_labels import DETAIL_SECTIONS  # noqa: E402

FIELDS = ("benefits", "required_documents", *(name for name, _ in DETAIL_SECTIONS))


def rows():
    for path in sorted((ROOT / "data" / "collected").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        for field in FIELDS:
            for item in record.get(field, []):
                yield [record["id"], field, item["en"], item.get("hi") or "(no Hindi: English is shown)", "", item.get("url", "")]


def main() -> int:
    target = ROOT / "docs" / "hindi_review.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["scheme", "section", "English", "Hindi on the site", "Corrected Hindi", "source"])
        writer.writerows(rows())
    print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
