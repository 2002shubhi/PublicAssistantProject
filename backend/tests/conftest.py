import os

import pytest

# Tests must not depend on a developer's local .env file.
os.environ['NERD_SKIP_DOTENV'] = '1'
# most tests describe the reviewed catalog; test_collect switches the collected records on
os.environ['INCLUDE_COLLECTED'] = '0'


@pytest.fixture(autouse=True)
def _isolate_local_data(tmp_path, monkeypatch):
    """No test reads the locally crawled page index, source health file or cached answers."""
    from app import answer_cache, freshness, page_search

    monkeypatch.setattr(page_search, "INDEX_PATH", tmp_path / "pages.jsonl")
    monkeypatch.setattr(freshness, "HEALTH_PATH", tmp_path / "source_health.json")
    answer_cache.clear()
    yield
    answer_cache.clear()
