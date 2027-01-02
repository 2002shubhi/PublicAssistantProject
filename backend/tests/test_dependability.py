import json
from datetime import date

import httpx

from app import answer_cache, page_search
from app.freshness import freshness_warning
from app.models import ApplicantProfile, ChatResponse, Language
from app.privacy import redact
from app.repository import get_scheme
from crawler.check_sources import check
from crawler.index import crawl, link_score, save_index
from crawler.sources import Fetcher, parse_html


# ---- privacy -------------------------------------------------------------------------------
def test_ids_and_phone_numbers_are_masked():
    for text in ["my aadhaar is 1234 5678 9012", "call 9876543210", "+91 98765-43210", "PAN ABCDE1234F",
                 "mail me a.b@example.com", "account 123456789012345"]:
        masked, changed = redact(text)
        assert changed and "[removed]" in masked, text


def test_ordinary_numbers_are_kept():
    for text in ["I have 2 hectares", "income 1,50,000 rupees", "Rs 5000 in 2026-27", "I am 63 years old"]:
        assert redact(text) == (text, False)


# ---- cache ---------------------------------------------------------------------------------
def test_cache_hit_and_personal_answers_are_not_stored():
    plain = ChatResponse(answer="a", citations=[], scheme_ids=["pmuy"])
    answer_cache.put("What is PMUY?", Language.en, plain)
    assert answer_cache.get("what is  pmuy", Language.en).answer == "a"
    assert answer_cache.get("what is pmuy", Language.hi) is None
    personal = ChatResponse(answer="b", citations=[], scheme_ids=[], profile=ApplicantProfile(age=60))
    answer_cache.put("I am 60", Language.en, personal)
    assert answer_cache.get("I am 60", Language.en) is None


# ---- freshness and source check ------------------------------------------------------------
def test_freshness_warnings():
    scheme = get_scheme("pmuy")
    url = scheme.sources[0].url
    assert freshness_warning(scheme, {url: {"status": "changed"}}) == "changed"
    assert freshness_warning(scheme, {}, today=date(2030, 1, 1)) == "stale"
    assert freshness_warning(scheme, {}, today=date.fromisoformat(scheme.sources[0].retrieved_at)) is None


def _fetcher(tmp_path, pages):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        body = pages.get(request.url.path)
        return httpx.Response(200, text=body, headers={"content-type": "text/html"}) if body else httpx.Response(404)

    return Fetcher(cache_dir=tmp_path / "cache", delay_seconds=0, ttl_hours=0,
                   client=httpx.Client(transport=httpx.MockTransport(handler)))


def _html(body, title="T"):
    return f"<html><head><title>{title}</title></head><body><form><p>{body}</p>{'<p>filler words here</p>' * 20}</form></body></html>"


def test_source_change_is_flagged_and_stays_flagged(tmp_path):
    url = "https://x.gov.in/s"
    first = check([url], _fetcher(tmp_path, {"/s": _html("Rs 500 per month")}), {})
    assert first[url]["status"] == "ok"
    second = check([url], _fetcher(tmp_path, {"/s": _html("Rs 750 per month")}), first)
    assert second[url]["status"] == "changed"
    third = check([url], _fetcher(tmp_path, {}), second)
    assert third[url]["status"] == "changed"  # an outage does not clear the warning


# ---- crawling ------------------------------------------------------------------------------
def test_form_wrapped_pages_keep_their_text_and_links_are_filtered():
    _, text, links = parse_html(
        '<form><nav><a href="/pension-scheme">Pension scheme</a></nav><p>Body text</p></form>'
        '<a href="https://evil.example.com/x">x</a>', "https://x.gov.in/")
    assert "Body text" in text
    assert links == [["https://x.gov.in/pension-scheme", "Pension scheme"]]


def test_crawl_follows_scheme_links_only(tmp_path):
    pages = {
        "/": _html('Home <a href="/pension">Pension scheme</a> <a href="/tender">Tender notice scheme</a> <a href="/about">About</a>'),
        "/pension": _html("Old age pension details"),
        "/tender": _html("tender"),
        "/about": _html("about"),
    }
    found = crawl(["https://x.gov.in/"], _fetcher(tmp_path, pages), log=lambda *_: None)
    assert [p.final_url for p in found] == ["https://x.gov.in/", "https://x.gov.in/pension"]
    assert link_score("https://x.gov.in/login-scheme", "login") == 0


# ---- searching the collected pages ---------------------------------------------------------
def _index(tmp_path):
    path = tmp_path / "idx.jsonl"
    rows = [
        {"url": "https://sje.rajasthan.gov.in/pension", "title": "Old age pension",
         "text": "Old age pension gives Rs 1150 per month to eligible senior citizens of Rajasthan.", "fetched_at": "2027-01-02"},
        {"url": "https://food.rajasthan.gov.in/ration", "title": "Ration card",
         "text": "Apply for a ration card at the nearest e-Mitra centre with address proof.", "fetched_at": "2027-01-02"},
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_search_works_in_english_and_hindi(tmp_path):
    path = _index(tmp_path)
    assert page_search.search_pages("old age pension amount", path=path)[0].title == "Old age pension"
    assert page_search.search_pages("वृद्धावस्था पेंशन कितनी है", path=path)[0].title == "Old age pension"
    assert page_search.search_pages("how to get a driving licence", path=path) == []


def test_without_ai_only_links_are_offered(tmp_path):
    answer = page_search.answer_from_pages("ration card", path=_index(tmp_path), use_ai=False)
    assert answer.label == "unconfirmed" and answer.answer == "" and answer.collected_on == "2027-01-02"
    assert answer.sources[0].url == "https://food.rajasthan.gov.in/ration"


class _Client:
    def __init__(self, reply):
        class Models:
            def generate_content(self, **kwargs):
                return type("R", (), {"text": reply})()

        self.models = Models()


def test_invented_numbers_are_rejected(tmp_path):
    path = _index(tmp_path)
    good = page_search.answer_from_pages("old age pension", client=_Client("It is Rs 1150 per month [1]."), path=path)
    assert good.answer.startswith("It is Rs 1150")
    bad = page_search.answer_from_pages("old age pension", client=_Client("It is Rs 9999 per month [1]."), path=path)
    assert "9999" not in bad.answer and "Rs 1150" in bad.answer  # falls back to the excerpt itself
    missing = page_search.answer_from_pages("old age pension", client=_Client("NOT_IN_PAGES"), path=path)
    assert missing.label == "unconfirmed" and not missing.answer and missing.sources


def test_index_merges_by_url(tmp_path):
    fetcher = _fetcher(tmp_path, {"/a": _html("first version")})
    page = fetcher.get("https://x.gov.in/a")
    target = tmp_path / "out.jsonl"
    assert save_index([page], target) == 1
    assert save_index([page], target) == 1


def test_hindi_draft_rejects_changed_numbers():
    from app.models import LocalizedText, Scheme
    from crawler.drafter import add_hindi

    scheme = get_scheme("pmuy").model_copy(deep=True)
    scheme.name = LocalizedText(en="Example")
    scheme.summary = LocalizedText(en="Gives Rs 500 a month")
    scheme.benefits, scheme.required_documents = [], []
    used = add_hindi(scheme, client=_Client(json.dumps(["\u0909\u0926\u093e\u0939\u0930\u0923", "\u0939\u0930 \u092e\u0939\u0940\u0928\u0947 900 \u0930\u0941\u092a\u092f\u0947"])))
    assert used == 1 and scheme.name.hi and scheme.summary.hi is None


def test_repeated_site_header_does_not_crowd_out_the_real_page(tmp_path):
    header = "Food Department helpline\nRation Card Application Status"
    rows = [{"url": f"https://food.gov.in/p{i}", "title": "Food", "text": f"{header}\nReport number {i}", "fetched_at": "2027-01-02"}
            for i in range(5)]
    rows.append({"url": "https://food.gov.in/RationCard", "title": "Food",
                 "text": f"{header}\nTo apply for ration cards visit an e-Mitra centre with documents.", "fetched_at": "2027-01-02"})
    path = tmp_path / "b.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert page_search.search_pages("How do I apply for a ration card?", path=path)[0].url.endswith("RationCard")


def test_lists_of_people_are_never_indexed():
    from crawler.index import lists_people

    merit = "\n".join(f"{i} SCHOLARSHIP/{4200000 + i} Student Name {i} 09-11-2005" for i in range(20))
    assert lists_people("https://x.gov.in/final%20merit.pdf", "", merit)
    assert link_score("https://x.gov.in/scheme/merit.pdf", "Scholarship merit list") == 0
    assert not lists_people("https://x.gov.in/pension", "Pension", "Rs 1150 per month from 01-04-2024.")
