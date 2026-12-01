from app.chat_retrieval import retrieve_schemes


def ids(question: str, top_k: int = 4) -> list[str]:
    return [item.scheme.id for item in retrieve_schemes(question, top_k=top_k)]


def test_acronym_and_alias_retrieval():
    assert ids("What benefits does PMUY provide?")[0] == "pmuy"
    assert ids("Tell me about Ujjwala")[0] == "pmuy"


def test_document_question_finds_svanidhi():
    assert ids("What documents does PM SVANidhi require?")[0] == "pm-svanidhi"


def test_comparison_retrieves_both_named_schemes():
    result = ids("Compare PMSBY and PMJJBY")
    assert {"pmsby", "pmjjby"} <= set(result)


def test_irrelevant_query_returns_no_records():
    assert ids("What is the weather on Mars?") == []


def test_top_k_is_bounded():
    assert len(ids("compare all available schemes", top_k=2)) == 2
