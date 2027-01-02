from crawler.sources import CrawlError, Page
from crawler.watch_orders import documents, waiting, watch

HOME = {"url": "https://x.gov.in/", "name": "Home"}
ORDERS = {"url": "https://x.gov.in/orders", "name": "Orders"}


class Fetch:
    def __init__(self, links):
        self.links = links

    def get(self, url):
        if self.links.get(url) is None:
            raise CrawlError("down")
        return Page(url=url, final_url=url, title="", text="", fetched_at="2027-01-02", links=self.links[url])


def test_only_files_and_orders_count():
    found = documents([["https://x.gov.in/a.PDF", "x"], ["https://x.gov.in/p?id=1", "आदेश (29/12/2026)"],
                       ["https://x.gov.in/about", "About us"]])
    assert set(found) == {"https://x.gov.in/a.PDF", "https://x.gov.in/p?id=1"}


def test_first_look_records_and_later_files_are_new_until_read():
    state = {}
    old = ["https://x.gov.in/old.pdf", "Old"]
    assert watch([HOME], Fetch({HOME["url"]: [old]}), state) == [] and waiting(state) == []
    news = [["https://x.gov.in/tender.pdf", "Tender"], ["https://x.gov.in/p.pdf", "पेंशन आदेश"]]
    watch([HOME], Fetch({HOME["url"]: [old, *news]}), state)
    assert [url for url, _ in waiting(state)] == ["https://x.gov.in/p.pdf", "https://x.gov.in/tender.pdf"]
    watch([HOME], Fetch({HOME["url"]: [old]}), state)  # dropping off the home page does not clear the reminder
    assert len(waiting(state)) == 2


def test_a_newly_added_page_does_not_flood_and_failures_are_reported():
    state = {}
    watch([HOME], Fetch({HOME["url"]: [["https://x.gov.in/a.pdf", "a"]]}), state)
    links = {HOME["url"]: None, ORDERS["url"]: [["https://x.gov.in/b.pdf", "b"]]}
    problems = watch([HOME, ORDERS], Fetch(links), state)
    assert len(problems) == 1 and waiting(state) == []
    problems = watch([HOME], Fetch({HOME["url"]: []}), state)
    assert "layout" in problems[0]
