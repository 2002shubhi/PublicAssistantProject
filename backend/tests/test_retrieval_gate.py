import pytest

from app.chat_retrieval import retrieve_schemes


def ids(question):
    return [item.scheme.id for item in retrieve_schemes(question)]


@pytest.mark.parametrize("question", [
    "Palanhar yojana kya hai", "free scooty for girls", "MGNREGA job card", "scholarship for students",
    "how to get a driving licence", "मुझे पेंशन के बारे में बताओ",
])
def test_uncovered_questions_match_nothing(question):
    assert ids(question) == []


def test_generic_words_alone_do_not_pull_in_farm_schemes():
    # "land", "loan" and "subsidy" are generic; none of the three farm subsidy schemes should be dragged in
    assert not set(ids("land loan subsidy")) & {"farm-pond-subsidy", "diggi-water-storage-subsidy", "agricultural-fencing-subsidy"}


@pytest.mark.parametrize("question,expected", [
    ("Tell me about PM-KISAN", "pm-kisan"),
    ("farm pond subsidy documents", "farm-pond-subsidy"),
    ("ujjwala gas connection", "pmuy"),
    ("फसल बीमा क्या है", "pmfby-rajasthan-2026"),
    ("पीएम किसान के लिए कौन से दस्तावेज चाहिए?", "pm-kisan"),
    ("what documents for sprinkler irrigation", "micro-irrigation-assistance"),
    ("TB patient nutrition support", "nikshay-poshan"),
    ("documents for disability support", "rajasthan-disability-support"),
])
def test_covered_questions_still_find_their_scheme(question, expected):
    assert expected in ids(question)


def test_naming_a_scheme_beats_the_gate():
    assert ids("PM-KISAN")[0] == "pm-kisan"


def test_gate_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("RETRIEVAL_REQUIRE_DISTINCTIVE", "0")
    assert ids("land loan subsidy")  # old looser behaviour
