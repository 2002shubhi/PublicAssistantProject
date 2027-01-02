"""Spot newly published official documents (orders, circulars, notifications). Run weekly, next to check_sources.

  python -m crawler.watch_orders              # look at the pages in data/sources/watch_pages.json
  python -m crawler.watch_orders --done URL   # you have read that document: stop listing it ("all" for every one)

check_sources notices a known page changing; a new order is a new file, which only a listing page reveals.
The first successful look at a page only records what is already there. Nothing is added to the site by this.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app  # noqa: E402,F401
from crawler.sources import CrawlError, Fetcher  # noqa: E402

PAGES_PATH = ROOT / "data" / "sources" / "watch_pages.json"
STATE_PATH = ROOT / "data" / "sources" / "watch_state.json"
DOCUMENT = (".pdf", ".doc", ".docx", ".xls", ".xlsx")
ORDER_WORDS = re.compile(r"\border\b|circular|notification|आदेश|परिपत्र|अधिसूचना", re.I)
# only used to list likely matches first; every new document is listed
TOPICS = {
    "pensions": r"pension|पेंशन|वृद्ध|विधवा|एकल ?नारी",
    "Palanhar": r"palanhar|पालनहार",
    "ration card": r"ration|nfsa|राशन|खाद्य सुरक्षा",
    "scholarship": r"scholarship|छात्रवृत्ति",
}


def documents(links: list) -> dict[str, str]:
    """Links that are files, or whose text says they are an order."""
    return {url: title for url, title in links
            if urlparse(url).path.lower().endswith(DOCUMENT) or ORDER_WORDS.search(title)}


def topics(title: str) -> list[str]:
    return [name for name, pattern in TOPICS.items() if re.search(pattern, title, re.I)]


def watch(pages: list[dict], fetcher: Fetcher, state: dict, today: str | None = None) -> list[str]:
    """Update state in place and return a line for every page that could not be checked properly."""
    today = today or date.today().isoformat()
    seen, checked = state.setdefault("documents", {}), state.setdefault("pages", {})
    problems = []
    first_look = {p["url"] for p in pages if p["url"] not in checked}
    found_now = []
    for page in pages:
        try:
            found = documents(fetcher.get(page["url"]).links)
        except CrawlError as exc:
            problems.append(f"{page['name']}: {exc}")
            continue
        if not found and checked.get(page["url"], {}).get("count"):
            problems.append(f"{page['name']}: no documents found although there were some before (layout change?)")
            continue
        checked[page["url"]] = {"checked_at": today, "count": len(found)}
        found_now.append((page, found))
    # record old pages' links as known first, so a file already listed elsewhere is never reported as new
    for page, found in sorted(found_now, key=lambda item: item[0]["url"] not in first_look):
        for url, title in found.items():
            if url not in seen:
                status = "known" if page["url"] in first_look else "new"
                seen[url] = {"title": title, "page": page["name"], "first_seen": today, "status": status}
    return problems


def waiting(state: dict) -> list[tuple[str, dict]]:
    items = [(url, d) for url, d in state.get("documents", {}).items() if d["status"] == "new"]
    return sorted(items, key=lambda item: (not topics(item[1]["title"]), item[1]["first_seen"], item[0]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--done", help='URL of a document you have read, or "all"')
    parser.add_argument("--state", default=str(STATE_PATH))
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Hindi titles on a Windows console
    path = Path(args.state)
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    problems: list[str] = []
    if args.done:
        urls = [url for url, _ in waiting(state)] if args.done == "all" else [args.done]
        if args.done != "all" and args.done not in state.get("documents", {}):
            print("That URL is not in the list.")
            return 2
        for url in urls:
            state["documents"][url]["status"] = "read"
    else:
        pages = json.loads(PAGES_PATH.read_text(encoding="utf-8"))
        problems = watch(pages, Fetcher(ttl_hours=0, render=True, delay_seconds=1.0), state)
        for line in problems:
            print("COULD NOT CHECK", line)
    path.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    items = waiting(state)
    print(f"{len(items)} new document(s) waiting to be read.")
    for url, doc in items:
        label = ", ".join(topics(doc["title"]))
        print(f"\n  {doc['title'] or '(no title)'}{f'  [may affect: {label}]' if label else ''}\n"
              f"  {url}\n  first seen {doc['first_seen']} on {doc['page']}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
