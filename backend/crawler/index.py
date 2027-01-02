"""Collect official pages into data/index/pages.jsonl so the site can search them instantly.

  python -m crawler.index --seeds data/sources/crawl_seeds.txt [--render] [--ocr] [--max-pages 25] [--depth 2]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app  # noqa: E402,F401  (loads .env)
from app.page_search import INDEX_PATH  # noqa: E402
from crawler.sources import CrawlError, Fetcher, Page  # noqa: E402

KEYWORDS = re.compile(
    r"scheme|yojana|yojna|pension|scholarship|subsidy|benefit|eligib|apply|ration|helpline|assistance|sahayata|welfare|"
    r"citizen|service|faq|guideline|योजना|पेंशन|छात्रवृत्ति|अनुदान|सहायता|पात्रता|आवेदन|राशन|सेवा|लाभ",
    re.I,
)
SKIP = re.compile(r"login|signin|captcha|\.(?:jpg|jpeg|png|gif|zip|rar|xlsx?|docx?|pptx?|mp4|apk)$|tender|recruit|gallery|photo", re.I)


PEOPLE_LIST = re.compile(r"merit|waiting.?list|provisional.?list|selection.?list|beneficiary.?list|result|seniority|चयन सूची|वरीयता", re.I)
BIRTH_DATE = re.compile(r"\b\d{1,2}[-/.]\d{1,2}[-/.](?:19[4-9]\d|20[01]\d)\b")


def lists_people(url: str, title: str, text: str) -> bool:
    """Merit, selection and beneficiary lists name private people; they are never indexed."""
    if len(BIRTH_DATE.findall(text)) >= 15:
        return True
    return bool(PEOPLE_LIST.search(f"{url} {title} {text[:600]}")) and len(re.findall(r"\d{5,}", text)) >= 10


def link_score(url: str, label: str) -> int:
    if SKIP.search(url) or SKIP.search(label) or PEOPLE_LIST.search(f"{url} {label}"):
        return 0
    return len(KEYWORDS.findall(f"{url} {label}"))


def read_seeds(path: str) -> list[str]:
    return [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def crawl(seeds: list[str], fetcher: Fetcher, max_pages: int = 25, depth: int = 2, log=print) -> list[Page]:
    """Breadth-first per seed, staying on the seed's host and following the most scheme-like links first."""
    pages: list[Page] = []
    seen: set[str] = set()
    for seed in seeds:
        host = urlparse(seed).hostname
        queue = [(100, 0, seed)]
        fetched = 0
        while queue and fetched < max_pages:
            queue.sort(key=lambda item: (item[1], -item[0]))
            _, level, url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            try:
                page = fetcher.get(url)
            except CrawlError as exc:
                log(f"  skip  {url}: {exc}")
                continue
            fetched += 1
            pages.append(page)
            log(f"  ok    [{page.via}] {url}  ({len(page.text)} chars)")
            if level < depth:
                for link, label in page.links:
                    score = link_score(link, label)
                    if score and link not in seen and urlparse(link).hostname == host:
                        queue.append((score, level + 1, link))
    return pages


def save_index(pages: list[Page], path: Path = INDEX_PATH) -> int:
    """Merge into the existing index (newer copy of a page wins)."""
    records: dict[str, dict] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                records[record["url"]] = record
    for page in pages:
        records[page.final_url] = {"url": page.final_url, "title": page.title, "text": page.text,
                                   "fetched_at": page.fetched_at, "via": page.via, "content_hash": page.content_hash}
    records = {url: r for url, r in records.items() if not lists_people(url, r["title"], r["text"])}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records.values()), encoding="utf-8")
    temporary.replace(path)
    return len(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", default=str(ROOT / "data" / "sources" / "crawl_seeds.txt"))
    parser.add_argument("--max-pages", type=int, default=25, help="per starting page")
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--render", action="store_true", help="use headless Edge/Chrome for JavaScript-only pages")
    parser.add_argument("--ocr", action="store_true", help="read scanned PDFs with Gemini (uses your key)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    fetcher = Fetcher(delay_seconds=args.delay, render=args.render, ocr=args.ocr)
    pages: list[Page] = []
    total = 0
    for seed in read_seeds(args.seeds):
        print(seed, flush=True)
        found = crawl([seed], fetcher, args.max_pages, args.depth, log=lambda message: print(message, flush=True))
        if found:  # save after every site, so stopping early loses nothing
            total = save_index(found)
            pages.extend(found)
    if not pages:
        print("Nothing fetched; the index was not changed.")
        return 1
    print(f"\nFetched {len(pages)} pages ({dict(Counter(p.via for p in pages))}). Index now holds {total} pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
