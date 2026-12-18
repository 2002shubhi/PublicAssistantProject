from app.chat_retrieval import retrieve_schemes


def ids(question: str, top_k: int = 4) -> list[str]:
    return [item.scheme.id for item in retrieve_schemes(question, top_k=top_k)]


def test_hindi_alias_finds_ujjwala():
    assert ids("उज्ज्वला योजना के क्या लाभ हैं?")[0] == "pmuy"


def test_hindi_alias_finds_fasal_bima():
    assert ids("मुझे फसल बीमा के बारे में बताएं")[0] == "pmfby-rajasthan-2026"


def test_hindi_alias_finds_kisan_samman():
    assert ids("किसान सम्मान निधि के दस्तावेज़")[0] == "pm-kisan"


def test_hindi_scheme_name_finds_machinery():
    assert ids("कृषि यंत्र सहायता")[0] == "agricultural-machinery-assistance"


def test_irrelevant_hindi_question_returns_nothing():
    assert ids("मौसम कैसा है") == []
