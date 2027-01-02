from types import SimpleNamespace as NS

from app.models import Language
from app.usage_limits import DailyBudget, web_session_allows
from app.web_tier import build_web_answer, is_official_domain, search_official_web


def chunk(title, uri="https://vertexaisearch.example/redirect/1"):
    return NS(web=NS(title=title, uri=uri))


def support(text, indices):
    return NS(segment=NS(text=text), grounding_chunk_indices=indices)


def response(text, chunks, supports, queries=("q",)):
    meta = NS(grounding_chunks=chunks, grounding_supports=supports, web_search_queries=list(queries))
    return NS(text=text, candidates=[NS(grounding_metadata=meta)])


def test_official_domain_rules():
    assert is_official_domain("rajasthan.gov.in")
    assert is_official_domain("www.myscheme.gov.in")
    assert is_official_domain("sso.rajasthan.gov.in")
    assert is_official_domain("nic.in")
    assert not is_official_domain("gov.in.evil.com")
    assert not is_official_domain("fakegov.in")
    assert not is_official_domain("timesofindia.com")


def test_official_page_backing_gives_official_found_with_coverage():
    text = "The scheme gives Rs 1000 a month. Apply at the e-Mitra counter.\nAGREEMENT: single"
    r = response(text, [chunk("rajasthan.gov.in"), chunk("someblog.com")],
                 [support("The scheme gives Rs 1000 a month.", [0]), support("Apply at the e-Mitra counter.", [1])])
    out = build_web_answer(r)
    assert out.label == "official_found"
    assert out.backed == 1 and out.total == 2          # only the official-backed sentence counts
    assert [s.domain for s in out.sources] == ["rajasthan.gov.in"]
    assert "AGREEMENT" not in out.answer


def test_only_unofficial_pages_means_no_answer_is_shown():
    r = response("Rs 5000 is paid.\nAGREEMENT: single", [chunk("newsite.com")], [support("Rs 5000 is paid.", [0])])
    out = build_web_answer(r)
    assert out.label == "unconfirmed" and out.answer == "" and out.sources == []


def test_lookalike_domain_is_not_official():
    r = response("It pays Rs 10.\nAGREEMENT: single", [chunk("rajasthan.gov.in.scam.com")], [support("It pays Rs 10.", [0])])
    assert build_web_answer(r).label == "unconfirmed"


def test_no_grounding_data_is_unconfirmed():
    out = build_web_answer(NS(text="I think it pays Rs 500.", candidates=[NS(grounding_metadata=None)]))
    assert out.label == "unconfirmed"


def test_disagreement_is_flagged():
    r = response("Page A says 60 days, page B says 90 days.\nAGREEMENT: disagree",
                 [chunk("rajasthan.gov.in")], [support("Page A says 60 days, page B says 90 days.", [0])])
    assert build_web_answer(r).label == "sources_disagree"


def test_search_calls_gemini_with_google_search_tool():
    seen = {}

    class Models:
        def generate_content(self, model, contents, config):
            seen["tools"] = config.tools
            seen["system"] = config.system_instruction
            return response("Info.\nAGREEMENT: single", [chunk("india.gov.in")], [support("Info.", [0])])

    out = search_official_web("what is X", Language.en, client=NS(models=Models()))
    assert out.label == "official_found"
    assert seen["tools"][0].google_search is not None
    assert "Do NOT say whether" in seen["system"]


def test_number_check_ignores_commas_and_devanagari_digits():
    from app.web_tier import numbers_preserved
    assert numbers_preserved("Rs 4,00,000 for 400,000 litres", "₹४००००० ... 400000 लीटर")
    assert not numbers_preserved("Rs 15,000", "₹ 5,000")
    assert not numbers_preserved("pays 6,000 per year", "सालाना भुगतान")  # a dropped number is a failure too


class FakeModels:
    def __init__(self, translation):
        self.translation = translation
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append(config)
        if config.tools:  # the grounded search
            return response("It pays Rs 6,000 a year.\nAGREEMENT: single", [chunk("pmkisan.gov.in")],
                            [support("It pays Rs 6,000 a year.", [0])])
        return NS(text=self.translation, candidates=[])


def test_hindi_visitor_gets_checked_translation_of_english_answer():
    models = FakeModels("यह प्रति वर्ष ₹6,000 देती है।")
    out = search_official_web("pm kisan kitna milta hai", Language.hi, client=NS(models=models))
    assert out.translated and "6,000" in out.answer and out.answer_en.startswith("It pays")
    assert "English" in models.calls[0].system_instruction  # the search itself is done in English


def test_translation_that_changes_a_number_falls_back_to_english():
    out = search_official_web("pm kisan", Language.hi, client=NS(models=FakeModels("यह प्रति वर्ष ₹5,000 देती है।")))
    assert not out.translated and out.answer.startswith("It pays Rs 6,000")


def test_translation_that_is_not_hindi_falls_back_to_english():
    out = search_official_web("pm kisan", Language.hi, client=NS(models=FakeModels("It pays Rs 6,000 a year.")))
    assert not out.translated


def test_english_visitor_makes_no_translation_call():
    models = FakeModels("unused")
    search_official_web("pm kisan", Language.en, client=NS(models=models))
    assert len(models.calls) == 1


def test_search_without_key_raises(monkeypatch):
    import pytest
    from app.chat_service import ChatUnavailableError
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ChatUnavailableError):
        search_official_web("x")


def test_web_limits(monkeypatch):
    monkeypatch.setenv("WEB_SEARCH_LIMIT_PER_SESSION", "1")
    assert web_session_allows(0) and not web_session_allows(1)
    monkeypatch.setenv("WEB_SEARCH_LIMIT_PER_DAY", "1")
    budget = DailyBudget("WEB_SEARCH_LIMIT_PER_DAY", 100)
    assert budget.try_use() and not budget.try_use()


def test_search_suggestions_are_carried_unchanged_with_a_shown_answer():
    r = response("It pays Rs 10.\nAGREEMENT: single", [chunk("rajasthan.gov.in")], [support("It pays Rs 10.", [0])])
    html = '<style>.c{}</style><div class="c"><a href="https://www.google.com/search?q=x">x</a></div>'
    r.candidates[0].grounding_metadata.search_entry_point = NS(rendered_content=html)
    assert build_web_answer(r).search_suggestions == html
    del r.candidates[0].grounding_metadata.search_entry_point
    assert build_web_answer(r).search_suggestions == ""


def test_mostly_unbacked_answer_is_withheld_but_official_links_are_offered():
    text = "## Documents\nIt pays Rs 10. Bring a photo. Bring a form. Visit the office.\nAGREEMENT: single"
    out = build_web_answer(response(text, [chunk("rajasthan.gov.in")], [support("It pays Rs 10.", [0])]))
    assert out.label == "unconfirmed" and out.answer == "" and out.total == 4
    assert [s.domain for s in out.sources] == ["rajasthan.gov.in"]


def test_a_weak_first_search_is_tried_once_more():
    weak = response("It pays Rs 10.\nAGREEMENT: single", [chunk("blog.com")], [support("It pays Rs 10.", [0])])
    good = response("It pays Rs 10.\nAGREEMENT: single", [chunk("rajasthan.gov.in")], [support("It pays Rs 10.", [0])])
    replies, asked = [weak, good], []

    class Models:
        def generate_content(self, **kwargs):
            asked.append(kwargs["contents"])
            return replies.pop(0)

    assert search_official_web("q?", client=NS(models=Models())).label == "official_found"
    assert len(asked) == 2 and asked[0] != asked[1]


def test_a_citation_covering_two_sentence_parts_counts_for_both():
    text = "It pays Rs 10 every month. Apply at the e-Mitra counter today.\nAGREEMENT: single"
    out = build_web_answer(response(text, [chunk("rajasthan.gov.in")],
                                    [support("every month. Apply at the e-Mitra counter today.", [0])]))
    assert out.backed == 2
