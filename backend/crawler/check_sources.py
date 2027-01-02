"""Check every source page behind the catalog: is it reachable, and has its text changed? Run weekly.

  python -m crawler.check_sources               # check all and update data/sources/source_health.json
  python -m crawler.check_sources --accept URL  # after re-reading a changed page, take the new text as the baseline
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app  # noqa: E402,F401
from app.freshness import HEALTH_PATH, load_health  # noqa: E402
from app.repository import load_schemes  # noqa: E402
from crawler.sources import CrawlError, Fetcher  # noqa: E402


def check(urls: list[str], fetcher: Fetcher, previous: dict, today: str | None = None) -> dict:
    today = today or date.today().isoformat()
    health = {}
    for url in urls:
        old = previous.get(url, {})
        try:
            page = fetcher.get(url)
        except CrawlError as exc:
            # could not look: keep what we knew, and record why for the maintainer
            health[url] = {**old, "status": "changed" if old.get("status") == "changed" else "unreachable",
                           "error": str(exc)[:200], "checked_at": today}
            continue
        baseline = old.get("baseline_hash") or page.content_hash
        health[url] = {"status": "ok" if page.content_hash == baseline else "changed", "baseline_hash": baseline,
                       "latest_hash": page.content_hash, "checked_at": today}
    return health


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--accept", help="URL whose new text you have reviewed")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args(argv)
    previous = load_health()
    if args.accept:
        entry = previous.get(args.accept)
        if not entry or "latest_hash" not in entry:
            print("That URL has no recorded text yet.")
            return 2
        entry.update(baseline_hash=entry["latest_hash"], status="ok")
        health = previous
    else:
        urls = sorted({source.url for scheme in load_schemes() for source in scheme.sources})
        health = check(urls, Fetcher(ttl_hours=0, render=args.render, delay_seconds=1.0), previous)
        for url, entry in health.items():
            print(f"{entry['status']:11} {url}" + (f"  ({entry['error']})" if entry["status"] == "unreachable" else ""))
        counts = {s: sum(e["status"] == s for e in health.values()) for s in ("ok", "changed", "unreachable")}
        print("\n" + ", ".join(f"{n} {s}" for s, n in counts.items()))
    HEALTH_PATH.write_text(json.dumps(health, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
