"""Box "Only this seller" of the job "stickers": one e-mail with everything a seller has for the owner."""

import json

import pytest

from conftest import ROOT
from sslib import state
from sslib.sticker_seller import seller_name
from test_stickers import Resp, Site, offer, run

LINK = "https://www.ebay.it/str/lupinthiefofstickers?_trksid=p4429486.m168239.l149086"


def mine(i, title, value, who="LupinThiefOfStickers", **more):
    return offer(i, title, value, seller={"username": who}, **more)


@pytest.mark.parametrize("typed, name", [
    (LINK, "lupinthiefofstickers"), ("LupinThiefOfStickers", "lupinthiefofstickers"), (" https://www.ebay.at/usr/a.b-c_1 ", "a.b-c_1"),
    ("https://www.ebay.it/itm/123", ""), ("two words", ""), ("x},price:[1..2]", ""), ("", "")])
def test_the_name_or_the_link_can_be_typed(typed, name):
    assert seller_name(typed) == name


def test_everything_of_the_seller_is_in_one_email():
    run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85 Burruchaga", 2)]}))                       # e-mailed by the daily job
    before = (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))
    site = Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85 Burruchaga", 2)], "EBAY_IT": [
        mine(2, "Figurina Calciatori Panini WC MEXICO 86 1986 N 84 MARADONA", 40), mine(3, "Figurina Calciatori Panini WC MEXICO 86 1986 N 85 BURRUCHAGA", 1.5),
        mine(4, "Figurina Calciatori Panini WC MEXICO 86 1986 N 50 ROSSI Da Album", 1), mine(5, "Panini Mexico 86 n. 86 Borghi", 1),
        mine(6, "Panini Mexico 86 n. 50 Rossi", 1, who="somebody"), mine(7, "Panini Mexico 86 scegli", 1),
        mine(8, "Panini Mexico 86 lotto n. 36, 84, 120", 30), mine(9, "Panini Italia 90 lotto 4 figurine", 100)]}, "100, 106, 128, 171")
    code, [(subject, html)] = run(site, SELLER=LINK)
    assert code == 0 and subject == "[STAMPS] Panini stickers from lupinthiefofstickers: 5 offer(s)"
    assert [i for i in range(1, 10) if f"itm/{i}'" in html] == [1, 2, 3, 8, 9]
    assert html.index("itm/2'") < html.index("itm/3'") < html.index("itm/1'")                       # by number, then price
    assert html.count("OVER YOUR LIMIT") == 3
    assert "2 different single stickers you miss, together 41.50 € without shipping" in html
    assert "3 offer(s) over your limit" in html and "Not included: 1" in html
    assert before == (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))       # the daily job is not changed
    searches = [(p, h) for u, p, h in site.calls if "/item/" not in u]
    assert {h["X-EBAY-C-MARKETPLACE-ID"] for _, h in searches} == {"EBAY_AT", "EBAY_IT"}
    assert all("sellers:{lupinthiefofstickers}" in p["filter"] and "itemLocationCountry" not in p["filter"] and "category_ids" not in p for p, _ in searches)


def test_an_unknown_name_never_shows_the_offers_of_others(caplog):
    code, mails = run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 84", 2, who="somebody")]}), SELLER="nobody")
    assert code == 1 and mails == [] and "The name of a shop can differ" in caplog.text
    assert run(Site({}), SELLER="two words")[0] == 2
    assert run(Site({}), SELLER="nobody", EBAY_CLIENT_ID="")[0] == 1


def test_a_seller_without_a_missing_sticker_still_gives_an_answer():
    code, [(subject, html)] = run(Site({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 86", 2)]}), SELLER="LupinThiefOfStickers")
    assert code == 0 and subject.endswith(": 0 offer(s)") and "0 different" in html


def test_a_failed_search_is_said():
    class Half(Site):
        def get(self, url, params, headers, **k):
            return Resp({}, 400) if headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT" else super().get(url, params, headers, **k)
    code, [(_, html)] = run(Half({"EBAY_AT": [mine(1, "Panini Mexico 86 n. 85", 2)]}), SELLER="lupinthiefofstickers")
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
