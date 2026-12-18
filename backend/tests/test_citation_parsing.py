from app.chat_service import _citations
from app.repository import load_schemes


def ids(answer):
    return {c.source_id for c in _citations(answer, load_schemes())}


def test_plain_marker():
    assert ids("Text [source:pmuy-current].") == {"pmuy-current"}


def test_marker_with_space():
    assert ids("Text [source: pmjjby-current] more") == {"pmjjby-current"}


def test_marker_with_several_ids():
    assert ids("Text [source: pmsby-current, pmjjby-current]") == {"pmsby-current", "pmjjby-current"}


def test_unknown_ids_are_ignored():
    assert ids("Text [source: made-up-id]") == set()
