"""Job romania since 28 Dec 2026: auctions, everything online after a change of the list, sets with a face value in RON."""

import json
from datetime import timedelta

import pytest

import scan
from conftest import ROOT
from sslib import state
from sslib.ebay_api import ALL_OFFERS
from sslib.matching import compile_words, match_listing
from sslib.scanner import wantlist_note
from sslib.wantlist import PAIR, Entry, entries_from_rows, load_csv, parse_michel, write_csv
from test_scan import ENV, NOW, FakeEbay, Mail, listing

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
WORDS = compile_words(CFG)
JOB = dict(ENV, JOB="romania")


def entry(michel, top, nominal=None, check="", desc="Set"):
    p = parse_michel(michel)
    return Entry("Romania", michel, p["start"], p["end"], p["kind"], p["variant"], p["extra"], desc, None if nominal else 26.0, top, "list", nominal, check)


OLD = entry("303-307", 5.0)
OWLS = entry("8018-8021", 5.27, 31.0)
ONE, BOTH = entry("Block 624", 2.82, 16.6), entry("Block 624 I+II", 5.64, 33.2)


def hits(title, price, *entries):
    return [e.michel for e, _ in match_listing(title, price, list(entries), [], WORDS)]


class Ebay(FakeEbay):
    """Remembers the whole request; `total`: how many listings eBay says there are."""
    def __init__(self, items, total=None):
        super().__init__(items)
        self.asked, self.total = [], total

    def get(self, url, **k):
        self.asked.append(k["params"])
        r = super().get(url, **k)
        if self.total:
            r._data["total"] = self.total
        return r


@pytest.fixture
def with_list(monkeypatch, tmp_path):
    """Run the job romania with these rows as its list."""
    before = scan.load_config                                    # the one of conftest.py with the fixed lists

    def run(rows, items, now=NOW, total=None, ok=True):
        write_csv(rows, tmp_path / "own.csv")

        def config(**k):
            cfg = before(**k)
            next(j for j in cfg["jobs"] if j["name"] == "romania")["wantlist"] = str(tmp_path / "own.csv")
            return cfg
        monkeypatch.setattr(scan, "load_config", config)
        mail, ebay = Mail(ok), Ebay(items, total)
        code = scan.main(now=now, env=JOB, session=ebay, sender=mail)
        return code, mail.sent, ebay, state.load_runs(state.RUNS_F)["jobs"]["romania"]["runs"][0]
    return run


# -- auctions -----------------------------------------------------------------------------------
def test_romania_asks_for_auctions_the_other_jobs_do_not(with_list):
    _, _, ebay, _ = with_list([OLD], [])
    assert [p.get("filter") for p in ebay.asked] == [ALL_OFFERS] and "AUCTION" in ALL_OFFERS and "FIXED_PRICE" in ALL_OFFERS
    assert [j["name"] for j in CFG["jobs"] if j.get("auctions")] == ["romania"]
    other = Ebay([])
    scan.main(now=NOW, env=dict(ENV, JOB="motifs"), session=other, sender=Mail())
    assert other.asked and not any("filter" in p for p in other.asked)


def test_an_auction_counts_with_the_price_now_and_the_email_says_so(with_list):
    items = [listing(1, "Rumänien Mi.Nr. 303-307 **", 1, auction=True, bid=4.5), listing(2, "Rumänien Mi.Nr. 303-307 **", 1, auction=True, bid=5.5)]
    _, [(subject, html)], _, _ = with_list([OLD], items)
    assert "1 new match" in subject and "itm/1" in html and "itm/2" not in html
    assert "For an auction it is the price now" in html and "Auction" in html and "ends" in html


def test_note_without_auctions():
    assert wantlist_note({}, []) == "Prices at or under your max price."


# -- everything online after a change of the list -----------------------------------------------
LATER = NOW + timedelta(days=1)
OLD_OFFER = listing(9, "Rumänien Mi.Nr. 303-307 **", 5.5, created="2026-12-01T07:00:00.000Z")


def test_a_higher_max_price_finds_what_was_online_before(with_list):
    assert with_list([OLD], [OLD_OFFER])[1] == []                                              # 5.50 is over 5.00
    assert with_list([OLD], [OLD_OFFER], now=LATER)[3]["checked"] == 0                         # same list: only new listings
    _, sent, _, run = with_list([entry("303-307", 6.0)], [OLD_OFFER], now=LATER + timedelta(days=1))
    assert run["checked"] == 1 and "itm/9" in sent[0][1]
    _, sent, _, run = with_list([entry("303-307", 6.0)], [OLD_OFFER], now=LATER + timedelta(days=2))
    assert sent == [] and run["checked"] == 0                                                  # once only


def test_a_new_row_searches_everything_again_but_never_sends_twice(with_list):
    assert len(with_list([OLD], [listing(8, "Rumänien Mi.Nr. 303-307 **", 2.0, created="2026-12-01T07:00:00.000Z")])[1]) == 1
    items = [listing(8, "Rumänien Mi.Nr. 303-307 **", 2.0, created="2026-12-01T07:00:00.000Z"),
             listing(7, "Rumänien Mi.8018-21 **", 2.0, created="2026-12-01T07:00:00.000Z")]
    _, [(_, html)], _, _ = with_list([OLD, OWLS], items, now=LATER)
    assert "itm/7" in html and "itm/8" not in html


def test_a_corrected_number_with_the_same_price_searches_everything_again(with_list):
    with_list([entry("303-306", 6.0)], [])
    assert len(with_list([entry("303-307", 6.0)], [OLD_OFFER], now=LATER)[1]) == 1


def test_after_a_failed_email_everything_is_searched_again(with_list):
    assert with_list([OLD], [listing(8, "Rumänien Mi.Nr. 303-307 **", 2.0, created="2026-12-01T07:00:00.000Z")], ok=False)[3]["status"] == "email failed"
    assert len(with_list([OLD], [listing(8, "Rumänien Mi.Nr. 303-307 **", 2.0, created="2026-12-01T07:00:00.000Z")], now=LATER)[1]) == 1


def test_another_order_or_description_is_no_change(with_list):
    with_list([OLD, OWLS], [])
    assert with_list([OWLS, entry("303-307", 5.0, desc="Other text")], [OLD_OFFER], now=LATER)[3]["checked"] == 0


def test_the_email_says_when_ebay_did_not_show_everything(with_list):
    offer = [listing(1, "Rumänien Mi.Nr. 303-307 **", 2.0)]
    assert "NOT COMPLETE: eBay shows only the newest 1 of 32000 listings" in with_list([OLD], offer, total=32000)[1][0][1]
    new = [listing(2, "Rumänien Mi.Nr. 303-307 **", 2.0, created=LATER.isoformat())]
    assert "NOT COMPLETE" not in with_list([OLD], new, now=LATER, total=32000)[1][0][1]        # only new ones: normal


def test_romania_reads_as_deep_as_ebay_allows():
    job = next(j for j in CFG["jobs"] if j["name"] == "romania")
    assert job["max_pages"] * CFG["page_limit"] == 10000


# -- what the e-mail shows ----------------------------------------------------------------------
def test_email_shows_michel_or_nominal_price_max_price_and_what_is_unsure(with_list):
    unsure = entry("8041-8044", 5.1, 30.0, check="number not confirmed", desc="Invazive")
    items = [listing(1, "Rumänien Mi.Nr. 303-307 **", 2), listing(2, "Rumänien 2022 Mi.8018-21 A **", 5), listing(3, "Rumänien 2022 Mi.8041-44 **", 5)]
    html = with_list([OLD, OWLS, unsure], items)[1][0][1]
    assert "303-307 · Set · Michel 26.00 € · max 5.00 €" in html
    assert "8018-8021 · Set · nominal 31.00 RON · max 5.27 €" in html
    assert "8041-8044 · Invazive · nominal 30.00 RON · max 5.10 €" in html and html.count("CHECK: number not confirmed") == 1 == html.count("CHECK:")


# -- matching of the new sets -------------------------------------------------------------------
def test_a_is_the_normal_set_only_for_the_new_sets():
    assert hits("Rumänien 2022 Eulen Mi.8018-21 A **", 5, OWLS) == ["8018-8021"] == hits("Rumänien 2022 Mi.8018-21 **", 5, OWLS)
    assert hits("Rumänien 2022 Eulen Mi.8018-21 B **", 5, OWLS) == []
    assert hits("Rumänien Mi.303-307 A **", 5, OLD) == []


@pytest.mark.parametrize("title", ["Block 624 I+II", "Block 624 I + II", "Block 624 I/II", "Bl.624 I und II", "Block 624 I, Block 624 II", "Block 624 I & 624 II", "Block 624 I-II"])
def test_both_types_of_a_block(title):
    assert hits(f"Rumänien 2015 {title} **", 5.5, ONE, BOTH) == ["Block 624 I+II"]


@pytest.mark.parametrize("title", ["Block 624", "Block 624 I", "Block 624 II", "Bl. 624 I Europa III", "Block 624 I, 1624 II", "Block 624 I + III", "Block 624, Mi. 1624 I+II"])
def test_one_type_of_a_block_has_the_lower_max_price(title):
    assert hits(f"Rumänien 2015 {title} **", 2.8, ONE, BOTH) == ["Block 624"]
    assert hits(f"Rumänien 2015 {title} **", 3.0, ONE, BOTH) == []


# -- the list -----------------------------------------------------------------------------------
def test_romanian_headers_of_the_excel():
    rows = [["An", "MichelCatNo", "Descriere", "Pret Michel 2009 MNH", "My max price"], ["", "303-307", "50 Ani", 26.0, 5.0]]
    [e] = entries_from_rows(rows, "Romania")[0]
    assert (e.michel, e.description, e.michel_eur, e.max_eur, e.nominal_ron, e.check) == ("303-307", "50 Ani", 26.0, 5.0, None, "")


def test_new_columns_round_trip_and_an_old_file_is_still_read(tmp_path):
    rows = [OLD, BOTH, entry("8041-8044", 5.1, 30.0, check="not sure")]
    write_csv(rows, tmp_path / "new.csv")
    assert load_csv(tmp_path / "new.csv") == rows and rows[1].extra == PAIR
    lines = (tmp_path / "new.csv").read_text(encoding="utf-8").splitlines()[:2]
    (tmp_path / "old.csv").write_text("\n".join(x.rsplit(";", 2)[0] for x in lines) + "\n", encoding="utf-8")
    assert load_csv(tmp_path / "old.csv") == [OLD]


def test_every_row_of_the_real_list_is_found_by_a_title_of_its_own():
    """Whatever the owner changes: a title with the number as in the list, at the max price, finds the row."""
    entries = load_csv(ROOT / "data" / "wantlist" / "romania.csv")
    for e in entries:
        number = e.michel if e.kind == "Block" else f"Mi.{e.michel}"
        title = f"Rumänien {number} {e.kind if e.kind == 'Kleinbogen' else ''} postfrisch"
        assert e in [x for x, _ in match_listing(title, e.max_eur, entries, [], WORDS)], title
    assert len({(e.michel, e.kind) for e in entries}) == len(entries), "a row is twice in the list"


# -- wrong matches of the first run on eBay (owner, 28 Dec 2026) ----------------------------------
EFIRO = Entry("Romania", "Block 1", 1, 1, "Block", "", "", "EFIRO", 90.0, 15.0, "list", year=1932)


def test_block_of_four_and_a_label_is_not_block_1(with_list):
    items = [listing(1, "Romania 1975 painting by Claude Monet. Block 4+1 #2468 MNH Free Shipping", 3), listing(2, "Romania 1932 Mi Block 1 MNH", 3)]
    html = with_list([EFIRO], items)[1][0][1]
    assert "itm/2" in html and "itm/1" not in html


def test_seven_values_are_not_block_7(with_list):
    seven = Entry("Romania", "BL7", 7, 7, "Block", "", "", "Colita Centenarul", 10.0, 3.0, "list")          # no year: the words alone must do it
    title = "Rumänien kpl 4er Block 7 Werte Mich. Nr. 4836-4842 von 1992 Postfrisch ."
    assert with_list([seven], [listing(1, title, 2)])[1] == []


@pytest.mark.parametrize("text", ["Block 4+1", "Block 4 + 1 Label", "Block 1+1", "Bl. 1 Leu", "Block 1 L", "Block 1 stamp", "Block 1 Marke", "Bloc 1 timbre", "4er Block 1 Wert", "Block 1 v"])
def test_quantity_or_value_is_not_a_block_number(text):
    assert hits(f"Rumänien {text} **", 1, EFIRO) == []


@pytest.mark.parametrize("text", ["Block 1", "Block 1+2", "Block 1 + 3 + 5", "Block 1, 5", "Block 1 Lenin", "Bl.1 EFIRO", "Block 1 Block", "Block 5, 1", "Block 1+stamps", "Block 1 Stamp Day",
                                  "Mi. Bl. nr. 1 stamps", "Michel Block 1 L", "Mi Block 5+1", "Mi. Nr. Block 1 L", "Block 1 V. Tepes"])
def test_block_numbers_are_still_read(text):
    assert hits(f"Rumänien {text} **", 1, EFIRO) == ["Block 1"]


@pytest.mark.parametrize("title, found", [("1932 Block 1", True), ("1933 Block 1", True), ("1931 Block 1", True), ("Mi. Block 1", True), ("1932 und 1975 Block 1", True),
                                          ("1975 Block 1", False), ("1934 Block 1", False), ("1930 Block 1", False)])
def test_a_title_with_only_another_year_is_another_stamp(with_list, title, found):
    assert bool(with_list([EFIRO], [listing(1, f"Rumänien {title} **", 3)])[1]) is found


def test_a_michel_number_after_a_plus_may_be_smaller():
    assert hits("Rumänien Mi. 320-328 + 303-307 **", 1, OLD) == ["303-307"]


@pytest.mark.parametrize("title, found", [
    ("Rumänien Ungarn CLUJ HARVESTER 35 ORIGINAL MNH OG Block 1", False), ("Rumänien Block 1 Familie Milano **", False), ("Rumänien Block 1 Miami **", False),
    ("Rumänien Mi 449 Block 1 **", True), ("Rumänien MiNr. Block 1 **", True), ("Rumänien Michel Block 1 **", True), ("Rumänien Block 1 Mich. **", True), ("Rumänien Block 1 1932 **", True)])
def test_only_block_and_a_number_needs_michel_or_a_year(with_list, title, found):
    assert bool(with_list([EFIRO], [listing(1, title, 3)])[1]) is found


def test_a_set_never_needs_a_year(with_list):
    assert with_list([OLD], [listing(1, "Rumänien MiNo.303-307 **", 3)])[1]


def test_the_harvester_of_the_owner_is_not_block_10(with_list):
    straja = Entry("Romania", "BL10", 10, 10, "Block", "", "", "Colita Straja Tarii", 25.0, 6.0, "list", year=1940)
    assert with_list([straja], [listing(1, "Rumänien Ungarn 1919 CLUJ HARVESTER 35 ORIGINAL MNH OG Block 10", 3)])[1] == []


def test_no_year_in_the_list_no_check(with_list):
    assert with_list([OLD], [listing(1, "Rumänien 1975 Mi.303-307 **", 3)])[1]


def test_the_michel_number_is_not_read_as_the_year(with_list):
    e = Entry("Romania", "1827-1832", 1827, 1832, "", "", "", "Scriitori", 9.0, 3.0, "list", year=1960)
    assert with_list([e], [listing(1, "Rumänien Mi.Nr. 1827-1832 **", 3)])[1]


def test_year_round_trip(tmp_path):
    write_csv([EFIRO, OLD], tmp_path / "y.csv")
    assert load_csv(tmp_path / "y.csv") == [EFIRO, OLD]


def test_years_of_the_real_list_can_be_read():
    assert all(e.year is None or 1858 <= e.year <= 2100 for e in load_csv(ROOT / "data" / "wantlist" / "romania.csv"))
