"""Box "Only this seller" of the job "stickers": one e-mail with everything a seller has for the owner."""

import json

import pytest

from conftest import ROOT
from sslib import state
from sslib.sticker_seller import typed_seller
from test_stickers import RULES, Resp, Site, offer, run

LINK = "https://www.ebay.it/str/lupinthiefofstickers?_trksid=p4429486.m168239.l149086"


def mine(i, title, value, who="lupin-1", **more):
    return offer(i, title, value, seller={"username": who}, **more)


@pytest.mark.parametrize("typed, expected", [
    (LINK, ("", "406223232261")), ("LupinThiefOfStickers", ("", "406223232261")),                # a known shop: by one of its offers
    ("https://www.ebay.it/str/other?_x=1", ("other", "")), (" https://www.ebay.at/usr/A.b-c_1 ", ("A.b-c_1", "")), ("Some_Name", ("Some_Name", "")),
    ("https://www.ebay.it/itm/406233443586?hash=item1234567890", ("", "406233443586")), ("https://www.ebay.at/itm/panini-86/406233443586", ("", "406233443586")),
    ("406233443586", ("", "406233443586")), ("two words", ("", "")), ("x},price:[1..2]", ("", "")), ("", ("", ""))])
def test_what_can_be_typed(typed, expected):
    assert typed_seller(typed, RULES["shops"]) == expected


class Shop(Site):
    """Like eBay: the real name "lupin-1" is known, any other name in the filter is ignored. The offer in the box has a seller."""
    known, group, ended = "lupin-1", False, False

    def get(self, url, params, headers, **k):
        if "get_item" in url:
            self.calls.append((url, params, headers))
            if self.ended or self.group and "legacy" in url:
                return Resp({}, 404)
            item = {"seller": {"username": "Lupin-1"}}
            return Resp({"items": [item]} if self.group else item)
        got = super().get(url, params, headers, **k)
        if "/item/" not in url and self.known and f"sellers:{{{self.known}}}" in params["filter"].lower():
            items = [i for i in got.data["itemSummaries"] if i["seller"]["username"].lower() == self.known]
            return Resp({"total": len(items), "itemSummaries": items})
        return got


def searches(site):
    return [(p, h) for u, p, h in site.calls if "/item/" not in u]


def test_everything_of_the_seller_is_in_one_email(caplog):
    caplog.set_level("INFO")
    run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85 Burruchaga", 2)]}))                       # e-mailed by the daily job
    before = (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))
    site = Shop({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85 Burruchaga", 2)], "EBAY_IT": [
        mine(2, "Figurina Calciatori Panini WC MEXICO 86 1986 N 84 MARADONA", 40), mine(3, "Figurina Calciatori Panini WC MEXICO 86 1986 N 85 BURRUCHAGA", 1.5),
        mine(4, "Figurina Calciatori Panini WC MEXICO 86 1986 N 50 ROSSI Da Album", 1), mine(5, "Panini Mexico 86 n. 86 Borghi", 1),
        mine(6, "Panini Mexico 86 n. 50 Rossi", 1, who="somebody"), mine(7, "Panini Mexico 86 scegli", 1),
        mine(8, "Panini Mexico 86 lotto n. 36, 84, 120", 30), mine(9, "Panini Italia 90 lotto 4 figurine", 100)]}, "100, 106, 128, 171")
    code, [(subject, html)] = run(site, SELLER=LINK)
    assert code == 0 and subject == "[STAMPS] Panini stickers from Lupin-1: 5 offer(s)"
    assert [i for i in range(1, 10) if f"itm/{i}'" in html] == [1, 2, 3, 8, 9]
    assert html.index("itm/2'") < html.index("itm/3'") < html.index("itm/1'")                       # by number, then price
    assert html.count("OVER YOUR LIMIT") == 3
    assert "2 different single stickers you miss, together 41.50 € without shipping" in html
    assert "3 offer(s) over your limit" in html and "Not included: 1" in html
    assert 'ONLY the offers of "Lupin-1": 3 searches on each of 2 sites' in caplog.text
    assert before == (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))       # the daily job is not changed
    calls = searches(site)
    assert len(calls) == 7 and {p["q"] for p, _ in calls} == {a["seller_query"] for a in RULES["albums"].values()}      # not the 48 of the daily run
    assert all(len(p["q"]) <= 100 for p, _ in calls)
    assert {h["X-EBAY-C-MARKETPLACE-ID"] for _, h in calls} == {"EBAY_AT", "EBAY_IT"}
    assert all("sellers:{Lupin-1}" in p["filter"] and "itemLocationCountry" not in p["filter"] and "category_ids" not in p for p, _ in calls)


def test_an_unknown_name_stops_after_one_page(caplog):
    everybody = {"EBAY_AT": [mine(i, "Panini Mexico 86 n. 84", 2, who=f"somebody{i}") for i in range(5)]}
    site = Shop(everybody)
    code, mails = run(site, SELLER="nobody")
    assert code == 1 and mails == [] and len(searches(site)) == 1
    assert 'eBay does not know the name "nobody"' in caplog.text and "link of one of the seller's offers" in caplog.text
    assert run(Shop({}), SELLER="two words")[0] == 2
    assert run(Shop({}), SELLER="nobody", EBAY_CLIENT_ID="")[0] == 1


def test_a_sure_name_works_even_when_ebay_ignores_it():
    site = Shop({"EBAY_IT": [mine(1, "Panini Mexico 86 n. 84", 2), mine(2, "Panini Mexico 86 n. 84", 2, who="somebody")]})
    site.known = ""
    code, [(subject, html)] = run(site, SELLER="https://www.ebay.it/itm/406233443586")
    assert code == 0 and subject.endswith(": 1 offer(s)") and "itm/1'" in html and "itm/2'" not in html
    assert {p["q"] for p, _ in searches(site)} >= {q for a in RULES["albums"].values() for q in a["queries"]}


def test_the_seller_of_an_offer_with_choices_and_of_an_ended_one(caplog):
    site = Shop({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 84", 2)]})
    site.group = True
    assert run(site, SELLER="406233443586")[0] == 0
    assert [p for u, p, _ in site.calls if "get_items_by_item_group" in u] == [{"item_group_id": "406233443586"}]
    site.ended = True
    assert run(site, SELLER="406233443586") == (1, []) and "does not show the seller of offer 406233443586" in caplog.text


def test_no_offers_of_these_albums(caplog):
    assert run(Shop({}), SELLER=LINK) == (1, []) and 'no Panini offers of these albums from "Lupin-1"' in caplog.text


def test_a_seller_without_a_missing_sticker_still_gives_an_answer():
    code, [(subject, html)] = run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 86", 2)]}), SELLER="lupin-1")
    assert code == 0 and subject.endswith(": 0 offer(s)") and "0 different" in html


def test_a_failed_search_is_said():
    class Half(Shop):
        def get(self, url, params, headers, **k):
            return Resp({}, 400) if headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT" else super().get(url, params, headers, **k)
    code, [(_, html)] = run(Half({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85", 2)]}), SELLER="lupin-1")
    assert code == 1 and "NOT COMPLETE" in html


def test_an_empty_box_is_a_normal_run_and_other_jobs_ignore_it():
    code, [(subject, _)] = run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85", 2)]}), SELLER="  ")
    assert subject == "[STAMPS] Panini stickers: 1 new match(es)"
    run(Site({}), SELLER="abc", JOB="romania")
    assert "romania" in json.loads(state.RUNS_F.read_text(encoding="utf-8"))["jobs"]


def test_the_box_in_the_workflow():
    wf = (ROOT / ".github" / "workflows" / "scan_stickers.yml").read_text(encoding="utf-8")
    assert "      seller:\n" in wf and "SELLER:             ${{ inputs.seller }}\n" in wf
    assert "inputs.seller" not in wf.split("run: python")[1]                     # typed text never goes into a shell command


def test_the_offer_number_is_asked_and_only_one_page_is_read_first():
    class Long(Shop):
        def get(self, url, params, headers, **k):
            got = super().get(url, params, headers, **k)
            got.data["next"] = "x"                                                  # always one more page
            return got
    site = Long({"EBAY_AT": [mine(i, "Panini Mexico 86 n. 84", 2, who="somebody") for i in range(5)]})
    assert run(site, SELLER="nobody")[0] == 1 and len(searches(site)) == 1
    site = Shop({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 84", 2)]})
    run(site, SELLER="406233443586")
    assert [p for u, p, _ in site.calls if "legacy" in u] == [{"legacy_item_id": "406233443586"}]
