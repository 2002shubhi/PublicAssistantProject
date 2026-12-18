import json

import httpx
import pytest

from crawler.drafter import draft_from_page, quote_is_on_page
from crawler.sources import CrawlError, Fetcher, Page, extract_text, is_allowed

HTML = """<html><head><title>Example Yojana</title></head><body>
<nav>Menu Home About</nav><script>var x=1;</script>
<h1>Example Yojana</h1>
<p>Under this scheme every eligible family receives Rs 5,000 per year as direct assistance. The scheme is run by the Department of Example.</p>
<ul><li>Applicants must submit a copy of the ration card with the application form.</li></ul>
<p>Applications are accepted through the departmental portal throughout the year for all residents of the state.</p>
</body></html>"""


def make_fetcher(tmp_path, routes):
    def handler(request: httpx.Request) -> httpx.Response:
        key = request.url.path
        status, body, headers = routes.get(key, (404, "", {}))
        return httpx.Response(status, text=body, headers=headers)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Fetcher(cache_dir=tmp_path, delay_seconds=0, client=client)


def test_allowlist():
    assert is_allowed("https://rajkisan.rajasthan.gov.in/x")
    assert is_allowed("https://pmuy.gov.in/")
    assert not is_allowed("https://evil.example.com/")
    assert not is_allowed("https://gov.in.evil.com/")
    assert not is_allowed("ftp://x.gov.in/")
    assert not is_allowed("https://user:pw@x.gov.in/")


def test_extract_text_skips_navigation_and_scripts():
    title, text = extract_text(HTML)
    assert title == "Example Yojana"
    assert "Menu Home" not in text and "var x" not in text
    assert "Rs 5,000 per year" in text


def test_fetch_ok_and_cached(tmp_path):
    fetcher = make_fetcher(tmp_path, {"/robots.txt": (404, "", {}), "/s": (200, HTML, {"content-type": "text/html"})})
    page = fetcher.get("https://x.gov.in/s")
    assert "ration card" in page.text and not page.from_cache
    assert fetcher.get("https://x.gov.in/s").from_cache


def test_robots_disallow_is_respected(tmp_path):
    fetcher = make_fetcher(tmp_path, {"/robots.txt": (200, "User-agent: *\nDisallow: /s", {}), "/s": (200, HTML, {"content-type": "text/html"})})
    with pytest.raises(CrawlError, match="robots.txt"):
        fetcher.get("https://x.gov.in/s")


def test_robots_server_error_blocks(tmp_path):
    fetcher = make_fetcher(tmp_path, {"/robots.txt": (503, "", {})})
    with pytest.raises(CrawlError):
        fetcher.get("https://x.gov.in/s")


def test_redirect_off_allowlist_is_refused(tmp_path):
    fetcher = make_fetcher(tmp_path, {"/robots.txt": (404, "", {}), "/s": (302, "", {"location": "https://evil.example.com/p"})})
    with pytest.raises(CrawlError, match="not an allowed"):
        fetcher.get("https://x.gov.in/s")


def test_pdf_is_reported_not_parsed(tmp_path):
    fetcher = make_fetcher(tmp_path, {"/robots.txt": (404, "", {}), "/s": (200, "%PDF", {"content-type": "application/pdf"})})
    with pytest.raises(CrawlError, match="PDF"):
        fetcher.get("https://x.gov.in/s")


class FakeModels:
    def __init__(self, payload):
        self.payload = payload

    def generate_content(self, model, **kwargs):
        class R:
            text = json.dumps(self.payload)

        return R()


class FakeClient:
    def __init__(self, payload):
        self.models = FakeModels(payload)


def page():
    title, text = extract_text(HTML)
    return Page(url="https://x.gov.in/s", final_url="https://x.gov.in/s", title=title, text=text, fetched_at="2026-12-18")


PAYLOAD = {
    "is_scheme": True, "name": "Example Yojana", "summary": "Yearly cash help.", "category": "social",
    "department": "Department of Example", "application_url": "https://elsewhere.example.com/apply", "open_questions": ["Income limit unclear"],
    "benefits": [
        {"text": "Rs 5,000 per year", "quote": "every eligible family receives Rs 5,000 per year as direct assistance"},
        {"text": "Free scooter", "quote": "every beneficiary also gets a free scooter at no cost"},  # invented -> must be dropped
    ],
    "required_documents": [{"text": "Ration card copy", "quote": "submit a copy of the ration card with the application form"}],
}


def test_draft_keeps_only_quoted_facts_and_is_needs_review():
    result = draft_from_page(page(), client=FakeClient(PAYLOAD), today="2026-12-18")
    scheme = result.scheme
    assert scheme.status.value == "needs_review"
    assert [b.en for b in scheme.benefits] == ["Rs 5,000 per year"]
    assert result.dropped_items == 1
    assert scheme.eligibility is None
    assert scheme.sources[0].verification_status == "needs_review"
    assert scheme.application_url == "https://x.gov.in/s"  # off-site link from the model is not trusted
    assert any("Income limit" in c.en for c in scheme.unresolved_conditions)


def test_draft_rejected_when_nothing_is_supported():
    payload = {**PAYLOAD, "benefits": [PAYLOAD["benefits"][1]], "required_documents": []}
    assert draft_from_page(page(), client=FakeClient(payload)).scheme is None


def test_duplicate_detection_by_name_even_when_links_differ():
    from app.repository import load_schemes

    from crawler.drafter import find_duplicate

    existing = load_schemes()
    candidate = draft_from_page(page(), client=FakeClient({**PAYLOAD, "name": "Pradhan Mantri Ujjwala Yojana (PMUY)"})).scheme
    assert find_duplicate(candidate, existing) == "pmuy"
    other = draft_from_page(page(), client=FakeClient(PAYLOAD)).scheme
    assert find_duplicate(other, existing) is None


def test_not_a_scheme_page():
    assert draft_from_page(page(), client=FakeClient({**PAYLOAD, "is_scheme": False})).scheme is None


def test_quote_matching_ignores_case_spacing_and_quotes():
    assert quote_is_on_page("EVERY  eligible family receives rs 5,000", "Every eligible\nfamily receives Rs 5,000 per year")
    assert not quote_is_on_page("short", "short text")
