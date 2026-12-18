"""Command line for the scheme crawler.

  Draft from pages:   python -m crawler.cli draft --url https://example.gov.in/scheme-page [--url ...] [--urls-file urls.txt]
  List drafts:        python -m crawler.cli list
  Publish a draft:    python -m crawler.cli promote <id> --reviewed-by "Your Name"

Run from the backend folder, or set PYTHONPATH=backend. Drafts go to data/candidates/ and never touch the live
catalog until you run `promote` (which still leaves the scheme marked needs_review).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app  # noqa: E402,F401  (loads .env)
from app.chat_service import ChatUnavailableError  # noqa: E402
from app.offline_answer import llm_configured  # noqa: E402
from app.repository import load_schemes  # noqa: E402

from crawler.drafter import draft_from_page, find_duplicate  # noqa: E402
from crawler.sources import CrawlError, Fetcher  # noqa: E402

CANDIDATES = ROOT / "data" / "candidates"
LIVE = ROOT / "data" / "schemes"


def _urls(args) -> list[str]:
    urls = list(args.url or [])
    if args.urls_file:
        urls += [line.strip() for line in Path(args.urls_file).read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    return urls


def cmd_draft(args) -> int:
    if not llm_configured("gemini"):
        print("Set GEMINI_API_KEY in .env first (drafting uses Gemini).")
        return 2
    urls = _urls(args)
    if not urls:
        print("Give at least one --url or --urls-file.")
        return 2
    fetcher = Fetcher(delay_seconds=args.delay, ttl_hours=args.cache_hours)
    existing = load_schemes()
    CANDIDATES.mkdir(parents=True, exist_ok=True)
    made = 0
    for url in urls:
        print(f"\n{url}")
        try:
            page = fetcher.get(url)
            print(f"  fetched ({len(page.text)} chars{', cached' if page.from_cache else ''}): {page.title[:80]}")
            result = draft_from_page(page)
        except (CrawlError, ChatUnavailableError) as exc:
            print(f"  SKIPPED: {exc}")
            continue
        if result.scheme is None:
            print(f"  NO DRAFT: {result.reason}")
            continue
        scheme = result.scheme
        record = scheme.model_dump(mode="json", by_alias=True, exclude_none=True)
        duplicate = find_duplicate(scheme, existing)
        record["crawl"] = {
            "page_url": page.final_url,
            "fetched_at": page.fetched_at,
            "facts_dropped_for_missing_evidence": result.dropped_items,
            "possible_duplicate_of": duplicate,
            "review_checklist": "Open the source page; confirm each benefit/document; add Hindi text; encode eligibility rules only from quoted evidence.",
        }
        path = CANDIDATES / f"{scheme.id}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        made += 1
        print(f"  DRAFT saved: {path.relative_to(ROOT)}  ({len(scheme.benefits)} benefits, {len(scheme.required_documents)} documents, "
              f"{result.dropped_items} unsupported facts dropped{', POSSIBLE DUPLICATE of ' + duplicate if duplicate else ''})")
    print(f"\n{made} draft(s) written to {CANDIDATES.relative_to(ROOT)}.")
    return 0


def cmd_list(_args) -> int:
    files = sorted(CANDIDATES.glob("*.json"))
    if not files:
        print("No drafts yet.")
    for path in files:
        record = json.loads(path.read_text(encoding="utf-8"))
        crawl = record.get("crawl", {})
        print(f"{record['id']}  [{record['category']}]  {record['name']['en']}\n    {crawl.get('page_url')}"
              + (f"\n    possible duplicate of: {crawl['possible_duplicate_of']}" if crawl.get("possible_duplicate_of") else ""))
    return 0


def cmd_promote(args) -> int:
    source = CANDIDATES / f"{args.id}.json"
    target = LIVE / f"{args.id}.json"
    if not source.is_file():
        print(f"No draft named {args.id}. Run `list`.")
        return 2
    if target.exists():
        print(f"{target.relative_to(ROOT)} already exists; not overwriting.")
        return 2
    record = json.loads(source.read_text(encoding="utf-8"))
    record.setdefault("crawl", {})["reviewed_by"] = args.reviewed_by
    target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    source.unlink()
    print(f"Published {args.id} to the catalog as needs_review (restart the app to load it). "
          "Change status to verified only after page-level verification (see README).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    draft = sub.add_parser("draft", help="crawl pages and write draft records")
    draft.add_argument("--url", action="append", help="official page URL (repeatable)")
    draft.add_argument("--urls-file", help="text file with one URL per line")
    draft.add_argument("--delay", type=float, default=2.0, help="seconds between requests to the same site")
    draft.add_argument("--cache-hours", type=float, default=24.0)
    draft.set_defaults(func=cmd_draft)
    sub.add_parser("list", help="list drafts").set_defaults(func=cmd_list)
    promote = sub.add_parser("promote", help="copy a reviewed draft into the live catalog")
    promote.add_argument("id")
    promote.add_argument("--reviewed-by", required=True, help="name of the person who read the source page")
    promote.set_defaults(func=cmd_promote)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
