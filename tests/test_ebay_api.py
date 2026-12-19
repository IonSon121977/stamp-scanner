from datetime import datetime, timezone

import pytest

from sslib.ebay_api import EbayError, get_token, search_new

CFG = {"marketplace": "EBAY_AT", "page_limit": 2, "max_pages": 5}


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


class FakeSession:
    """Answers GET with the given pages in order; records every request."""
    def __init__(self, pages=(), token_status=200, error=None):
        self.pages, self.calls, self.token_status, self.error = list(pages), [], token_status, error or {}

    def post(self, url, **k):
        self.calls.append(("POST", url, k))
        return Resp(self.token_status, {"access_token": "T0K"} if self.token_status == 200 else self.error)

    def get(self, url, **k):
        self.calls.append(("GET", url, k))
        return self.pages.pop(0)


def item(i, created):
    return {"itemId": f"v1|{i}|0", "title": f"t{i}", "itemCreationDate": created}


def test_token_needs_both_keys():
    with pytest.raises(EbayError, match="missing"):
        get_token("", "x", FakeSession())


def test_token_ok_and_error_without_leaking(caplog):
    s = FakeSession()
    assert get_token("ID", "SECRET", s) == "T0K"
    _, url, k = s.calls[0]
    assert url.endswith("/identity/v1/oauth2/token") and k["auth"] == ("ID", "SECRET")
    assert k["data"]["grant_type"] == "client_credentials"
    with pytest.raises(EbayError, match=r"HTTP 401 \(invalid_client\)$"):
        get_token("ID", "SECRET", FakeSession(token_status=401, error={"error": "invalid_client",
                                                                       "error_description": "client authentication failed"}))
    with pytest.raises(EbayError, match=r"HTTP 401$"):                  # anything but a plain code: not shown
        get_token("ID", "SECRET", FakeSession(token_status=401, error={"error": "bad <b>stuff</b> SECRET"}))
    assert "SECRET" not in caplog.text and "T0K" not in caplog.text


def test_search_pages_until_older_than_cutoff(caplog):
    cutoff = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)
    s = FakeSession([
        Resp(200, {"total": 9, "next": "x", "itemSummaries": [item(1, "2026-12-18T07:00:00.000Z"),
                                                              item(2, "2026-12-17T09:00:00.000Z")]}),
        Resp(200, {"total": 9, "next": "x", "itemSummaries": [item(3, "2026-12-17T08:30:00.000Z"),
                                                              item(4, "2026-12-17T07:59:00.000Z")]}),
        Resp(200, {"total": 9, "next": "x", "itemSummaries": [item(5, "2026-12-17T07:00:00.000Z")]}),
    ])
    items, info = search_new("T0K", "Rumänien", "47169", CFG, cutoff, s, "romania")
    assert [i["itemId"] for i in items] == ["v1|1|0", "v1|2|0", "v1|3|0"]
    assert info == {"total": 9, "pages": 2}
    _, url, k = s.calls[0]
    assert url.endswith("/buy/browse/v1/item_summary/search")
    assert k["headers"]["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_AT"
    assert k["params"] == {"q": "Rumänien", "category_ids": "47169", "sort": "newlyListed", "limit": 2, "offset": 0}
    assert s.calls[1][2]["params"]["offset"] == 2
    assert "T0K" not in caplog.text


def test_search_first_run_stops_at_max_pages_or_last_page():
    pages = [Resp(200, {"total": 99, "next": "x", "itemSummaries": [item(i, None), item(i + 50, None)]})
             for i in range(10)]
    items, info = search_new("T", "q", "1", CFG, None, FakeSession(pages))
    assert info["pages"] == 5 and len(items) == 10
    items, info = search_new("T", "q", "1", CFG, None, FakeSession([Resp(200, {"total": 1, "itemSummaries": [item(1, None)]})]))
    assert info["pages"] == 1 and len(items) == 1


def test_search_retries_once_then_raises():
    ok = Resp(200, {"total": 0, "itemSummaries": []})
    assert search_new("T", "q", "1", CFG, None, FakeSession([Resp(503, {}), ok]))[1]["total"] == 0
    with pytest.raises(EbayError, match="HTTP 503"):
        search_new("T", "q", "1", CFG, None, FakeSession([Resp(503, {}), Resp(503, {})]))
    with pytest.raises(EbayError, match="HTTP 403"):
        search_new("T", "q", "1", CFG, None, FakeSession([Resp(403, {})]))


def test_search_whole_category_sends_no_q():
    s = FakeSession([Resp(200, {"total": 0, "itemSummaries": []})])
    search_new("T", "", "139790", CFG, None, s)
    assert s.calls[0][2]["params"] == {"category_ids": "139790", "sort": "newlyListed", "limit": 2, "offset": 0}
