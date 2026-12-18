"""Polite, allow-listed page fetching and plain-text extraction (standard library + httpx only)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import httpx

USER_AGENT = "RajasthanAssistantNerdBot/0.1 (research prototype; reads public official pages)"
MAX_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 30000
MAX_REDIRECTS = 3


def allowed_suffixes() -> tuple[str, ...]:
    """Only official Indian government domains by default; override with CRAWL_ALLOWED_DOMAINS=a.gov.in,b.nic.in."""
    configured = os.getenv("CRAWL_ALLOWED_DOMAINS", "gov.in,nic.in")
    return tuple(item.strip().lower().lstrip(".") for item in configured.split(",") if item.strip())


def is_allowed(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in allowed_suffixes())


class CrawlError(RuntimeError):
    """A page could not be fetched for a reason the user should be told about."""


@dataclass
class Page:
    url: str
    final_url: str
    title: str
    text: str
    fetched_at: str
    from_cache: bool = False


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form", "iframe", "button", "select"}
    BLOCK = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip_depth:
            self.parts.append(data)


def extract_text(html: str) -> tuple[str, str]:
    """Return (title, readable text) from HTML."""
    parser = _TextExtractor()
    parser.feed(html)
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in "".join(parser.parts).splitlines()]
    text = "\n".join(line for line in lines if line)
    return re.sub(r"\s+", " ", parser.title).strip(), text[:MAX_TEXT_CHARS]


class Fetcher:
    def __init__(self, cache_dir: str | Path | None = None, delay_seconds: float = 2.0, ttl_hours: float = 24.0,
                 client: httpx.Client | None = None) -> None:
        self.cache_dir = Path(cache_dir or os.getenv("CRAWL_CACHE_DIR", ".crawl_cache"))
        self.delay_seconds = delay_seconds
        self.ttl_seconds = ttl_hours * 3600
        self.client = client or httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}, follow_redirects=False)
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}

    # ---- helpers -------------------------------------------------------------------------
    def _wait(self, host: str) -> None:
        wait = self.delay_seconds - (time.monotonic() - self._last_request.get(host, -1e9))
        if wait > 0:
            time.sleep(wait)
        self._last_request[host] = time.monotonic()

    def _robots_for(self, url: str) -> robotparser.RobotFileParser | None:
        """None means 'everything allowed'. Rules follow RFC 9309: missing file (4xx) allows, server error (5xx) blocks."""
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin in self._robots:
            return self._robots[origin]
        self._wait(parsed.netloc)
        parser: robotparser.RobotFileParser | None
        try:
            response = self.client.get(origin + "/robots.txt")
        except httpx.HTTPError as exc:
            raise CrawlError(f"Could not read robots.txt for {parsed.netloc} ({type(exc).__name__}); not crawling.") from exc
        if response.status_code >= 500:
            raise CrawlError(f"robots.txt for {parsed.netloc} returned {response.status_code}; not crawling.")
        if response.status_code >= 400:
            parser = None
        else:
            parser = robotparser.RobotFileParser()
            parser.parse(response.text.splitlines())
        self._robots[origin] = parser
        return parser

    def _cache_path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")

    # ---- public --------------------------------------------------------------------------
    def get(self, url: str) -> Page:
        if not is_allowed(url):
            raise CrawlError(f"{url} is not on the allowed official-domain list ({', '.join(allowed_suffixes())}).")
        cache = self._cache_path(url)
        if cache.is_file() and time.time() - cache.stat().st_mtime < self.ttl_seconds:
            return Page(**{**json.loads(cache.read_text(encoding="utf-8")), "from_cache": True})

        current = url
        for _ in range(MAX_REDIRECTS + 1):
            if not is_allowed(current):
                raise CrawlError(f"Redirected to {current}, which is not an allowed official domain.")
            robots = self._robots_for(current)
            if robots is not None and not robots.can_fetch(USER_AGENT, current):
                raise CrawlError(f"robots.txt asks crawlers not to fetch {current}.")
            self._wait(urlparse(current).netloc)
            try:
                response = self.client.get(current)
            except httpx.HTTPError as exc:
                raise CrawlError(f"Could not fetch {current} ({type(exc).__name__}).") from exc
            if response.status_code in {301, 302, 303, 307, 308} and response.headers.get("location"):
                current = urljoin(current, response.headers["location"])
                continue
            break
        else:
            raise CrawlError("Too many redirects.")

        if response.status_code != 200:
            raise CrawlError(f"{current} returned HTTP {response.status_code}.")
        content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
            raise CrawlError(f"{current} is {content_type or 'an unknown type'}; only web pages are supported (PDFs need a text-extraction step that is not built yet).")
        if len(response.content) > MAX_BYTES:
            raise CrawlError(f"{current} is larger than {MAX_BYTES // 1024} KB.")

        title, text = extract_text(response.text) if content_type != "text/plain" else ("", response.text[:MAX_TEXT_CHARS])
        if len(text) < 200:
            raise CrawlError(f"{current} has almost no readable text (it may need JavaScript to load).")
        page = Page(url=url, final_url=current, title=title, text=text, fetched_at=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({k: v for k, v in page.__dict__.items() if k != "from_cache"}, ensure_ascii=False), encoding="utf-8")
        return page
