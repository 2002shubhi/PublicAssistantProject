from app import page_search
from crawler.publish_index import mask


def test_private_numbers_are_masked_but_helplines_stay():
    text = "Call 9876543210 or 0141-2740637 or 1800-180-6030, write a.b@gmail.com or ssp-rj@nic.in"
    assert mask(text) == "Call [removed] or 0141-2740637 or 1800-180-6030, write [removed] or ssp-rj@nic.in"


def test_shipped_copy_is_used_when_there_is_no_local_crawl(tmp_path, monkeypatch):
    shipped = tmp_path / "shipped.jsonl"
    shipped.write_text('{"url": "https://x.gov.in/", "title": "T", "text": "Ration card application steps"}\n', encoding="utf-8")
    monkeypatch.setattr(page_search, "INDEX_PATH", tmp_path / "missing.jsonl")
    monkeypatch.setattr(page_search, "SHIPPED_INDEX_PATH", shipped)
    assert page_search.load_index()[0]
