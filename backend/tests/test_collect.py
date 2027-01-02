import pytest

from app.chat_retrieval import retrieve_schemes
from app.models import Language
from app.repository import get_scheme, load_schemes
from app.scheme_labels import screenable
from app.services import evaluate_scheme
from app.models import ApplicantProfile
from crawler.collect import accept, collect
from crawler.legacy_hindi import fix_legacy_hindi, to_unicode
from crawler.sources import Page


@pytest.fixture
def with_collected(monkeypatch):
    monkeypatch.setenv("INCLUDE_COLLECTED", "1")
    load_schemes.cache_clear()
    yield
    load_schemes.cache_clear()


def _page(text):
    return Page(url="https://x.gov.in/a", final_url="https://x.gov.in/a", title="T", text=text, fetched_at="2027-01-02")


def test_old_font_hindi_is_converted():
    assert to_unicode("tuvk/kkj") == "जनआधार"
    assert to_unicode("ikyugkj ;kstuk esa vkosnu") == "पालनहार योजना में आवेदन"
    assert to_unicode("jktLFkku ljdkj") == "राजस्थान सरकार"
    assert "rajasthan.gov.in" in to_unicode("ssp rajasthan.gov.in")


def test_english_and_unicode_pages_are_untouched():
    for text in ["The scheme is for residents of the state and the application is online. " * 3, "पालनहार योजना में आवेदन " * 10]:
        assert fix_legacy_hindi(text) == text


def test_items_must_quote_the_page_and_not_add_numbers():
    page = _page("The pension is Rs 1450 per month for residents. Call 9876543210 for the officer.")
    good = {"en": "Rs 1450 a month", "hi": "1450 रुपये प्रति माह", "quote": "The pension is Rs 1450 per month"}
    assert accept(good, "benefits", page).url == "https://x.gov.in/a"
    assert accept({**good, "en": "Rs 2000 a month"}, "benefits", page) is None
    assert accept({**good, "quote": "Pension of Rs 1450 is given monthly"}, "benefits", page) is None
    personal = {"en": "Officer 9876543210", "hi": "", "quote": "Call 9876543210 for the officer."}
    assert accept(personal, "contacts", page) is None
    assert accept({**good, "hi": "900 रुपये"}, "benefits", page).hi is None


def test_rejected_items_are_removed_and_no_check_means_no_record():
    spec = {"id": "x", "name": {"en": "X", "hi": None}, "focus": "x", "category": "social", "department": "D",
            "application_url": "https://x.gov.in/", "urls": ["https://x.gov.in/a"]}

    class Fetch:
        def get(self, url):
            return _page("Benefit is Rs 500 per month. Bring your ration card along with you.")

    def ask(spec, page, client):
        return {"benefits": [{"en": "Rs 500 a month", "hi": "", "quote": "Benefit is Rs 500 per month."}],
                "required_documents": [{"en": "Ration card", "hi": "", "quote": "Bring your ration card along with you."}]}

    record = collect(spec, Fetch(), None, ask=ask, check=lambda *a: {0}, log=lambda *_: None)
    assert not record.benefits and record.required_documents and record.label == "incomplete"

    def broken(*a):
        raise RuntimeError

    assert collect(spec, Fetch(), None, ask=ask, check=broken, log=lambda *_: None) is None


def test_a_shared_document_name_is_not_a_match(with_collected):
    # "caste certificate" is on the scholarship's document list; only the certificate's own page may answer
    assert [m.scheme.id for m in retrieve_schemes("How do I get a caste certificate?")] == ["caste-certificate"]
    assert retrieve_schemes("Palanhar yojana kya hai")[0].scheme.id == "palanhar"
    assert retrieve_schemes("scholarship for college students")[0].scheme.id == "sje-scholarship"


def test_collected_records_are_labelled_and_never_screened_as_eligible(with_collected):
    palanhar = get_scheme("palanhar")
    assert palanhar.label == "official_page" and palanhar.required_documents[0].url.startswith("https://")
    assert "palanhar" not in {s.id for s in screenable(load_schemes())}
    widow = get_scheme("rajasthan-widow-support")  # fills in the old placeholder, keeping its relevance rule
    assert widow.confidence == "official_page" and widow.relevance is not None
    result = evaluate_scheme(widow, ApplicantProfile(resident_state="Rajasthan", is_widowed=True, age=60), Language.en)
    assert result.decision.value == "insufficient_information"
    assert len([s for s in load_schemes() if s.id == "rajasthan-widow-support"]) == 1
