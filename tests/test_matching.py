"""Titles here are written in the style of ebay.at stamp listings. They are NOT real seller titles
yet: replace / extend them with real ones from the first API run."""

import json

import pytest

from conftest import FIXTURES, ROOT
from sslib.matching import compile_words, find_refs, match_listing
from sslib.wantlist import import_excel

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
WORDS = compile_words(CFG)
COUNTRY = ["rumänien", "romania"]          # the country check, where a job asks for it
ENTRIES = import_excel(FIXTURES / "romania_sample.xls", "Romania")[0]     # a fixed list, not the owner's current one


def hits(title, price=1.0):
    return sorted((e.michel, e.kind) for e, _ in match_listing(title, price, ENTRIES, COUNTRY, WORDS))


@pytest.mark.parametrize("title", [
    "Rumänien 1932 Mi.Nr. 303-307 postfrisch **",
    "Rumänien MiNr 303/307 ** Geographische Gesellschaft",
    "Romania 1932 Mi-Nr.303-07 MNH",
    "RUMÄNIEN Michel-Nr. 303 - 307 ungebraucht mit Falz *",
    "Rumänien Mi. 303 bis 307 *",
])
def test_complete_set_in_many_spellings(title):
    assert hits(title) == [("303-307", "")]


@pytest.mark.parametrize("title, why", [
    ("Rumänien Mi.Nr. 303-307 gestempelt", "used"),
    ("Rumänien Mi.Nr. 303-307 o", "used sign"),
    ("Rumänien Mi.Nr. 303-307 FDC **", "cover"),
    ("Rumänien Mi.Nr. 303-307", "no mint word"),
    ("Bulgarien Mi.Nr. 303-307 **", "other country"),
    ("Rumänien Mi.Nr. 303-306 **", "incomplete set"),
    ("Rumänien Mi.Nr. 300-310 **", "larger lot, not the set"),
    ("Rumänien Mi.Nr. 305 **", "single stamp of the set"),
    ("Rumänien 1932 303-307 **", "no Michel marker"),
    ("Rumänien 1418-1420 Jahrgang **", "bare numbers / years"),
])
def test_no_match(title, why):
    assert hits(title) == [], why


def test_price_must_be_at_or_under_max():
    t = "Rumänien Mi.Nr. 303-307 **"
    assert hits(t, 6.0) == [("303-307", "")]
    assert hits(t, 6.01) == []
    assert match_listing(t, None, ENTRIES, COUNTRY, WORDS) == []        # not EUR / no price


def test_variant_letter_must_be_named_and_equal():
    assert hits("Rumänien Mi 372-374X **", 10) == [("372-374X", "")]
    assert hits("Rumänien Mi 372-374 Y **", 10) == [("372-374Y", "")]
    assert hits("Rumänien Mi 372X-374X postfrisch", 10) == [("372-374X", "")]
    assert hits("Rumänien Mi 372-374 **", 10) == []
    assert hits("Rumänien Mi 1738B-1749B **", 10) == [("1738B-1749B", "")]
    assert hits("Rumänien Mi 1161 **", 40) == []
    assert hits("Rumänien Mi 1161x **", 40) == [("1161x", "")]


def test_block_only_matches_block_entries():
    assert hits("Rumänien Block 1 EFIRO postfrisch", 20) == [("Block 1", "Block")]
    assert hits("Rumänien Bl. 42 **", 50) == [("Bl 42", "Block")]
    assert hits("Rumänien Mi. 1 **", 20) == []
    assert hits("Rumänien Mi.Nr. 457 Viererblock **", 5) == [("457", "")]


def test_kleinbogen_only_matches_kleinbogen_entry():
    assert hits("Rumänien Mi 867-873 Kleinbogen **", 6) == [("867-873", "Kleinbogen")]
    assert hits("Rumänien Mi 867-873 **", 6) == [("867-873", "")]
    assert hits("Rumänien Mi 867-873 Kleinbogen **", 12) == []


def test_zierfeld_must_be_named_exactly_when_wanted():
    assert hits("Rumänien Mi 1647-1654 Zf **", 17) == [("1647-1654 Zf", "")]
    assert hits("Rumänien Mi 1647-1654 mit Zierfeld **", 17) == [("1647-1654 Zf", "")]
    assert hits("Rumänien Mi 1647-1654 **", 17) == []
    assert hits("Rumänien Mi 1658-1661 **", 1.38) == [("1658-1661", "")]
    assert hits("Rumänien Mi 1658-1661 Zf **", 1.38) == [("1658-1661 Zf", "")]   # own Zf entry


def test_list_of_sets_in_one_title():
    assert hits("Rumänien Mi. 303-307, 320-328 u. 336-338 **", 6) == [
        ("303-307", ""), ("320-328", ""), ("336-338", "")]
    assert hits("Rumänien Mi. 303-307 + 339-345 **", 6) == [("303-307", ""), ("339-345", "")]


def test_ref_text_shows_why():
    [(entry, text)] = match_listing("Rumänien 1932 Mi.Nr. 303-307 **", 5, ENTRIES, COUNTRY, WORDS)
    assert entry.michel == "303-307" and text == "Mi.Nr. 303-307"


def test_find_refs_details():
    refs = find_refs("Mi 1162-64 und Bl. 12")
    assert [(r.start, r.end, r.block) for r in refs] == [(1162, 1164, False), (12, 12, True)]
    assert find_refs("Mint condition 303-307") == []
    assert find_refs("Mi 307-303") == []


def test_ungebraucht_is_not_read_as_used():
    assert hits("Rumänien Mi 418 ungebraucht", 20) == [("418", "")]


def test_no_country_words_means_no_country_check():
    assert [e.michel for e, _ in match_listing("1932 Mi.Nr. 303-307 **", 5, ENTRIES, [], WORDS)] == ["303-307"]
    assert match_listing("Bulgarien Mi.Nr. 303-307 **", 5, ENTRIES, COUNTRY, WORDS) == []


def test_dutch_blok_is_a_block_reference():
    from sslib.matching import find_refs
    assert [(r.start, r.block) for r in find_refs("België 2016 Blok 206 postfris")] == [(206, True)]
