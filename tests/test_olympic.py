"""Job "olympic": sets of data/olympic/europe.csv the owner does not have. Titles are invented in ebay.at style."""

import csv
import json
import re
from datetime import datetime, timezone

import pytest

import scan
from conftest import ROOT
from sslib import setlist, state
from sslib.countries import country_of
from sslib.setlist import (PRICED, UNPRICED, load_collection, load_sets, needed_michel, parse_number, sets_job,
                           sets_matches)
from sslib.theme import compile_rules

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "olympic")
LIST_F = ROOT / JOB["list"]
EXCLUDED = compile_rules(CFG).countries
HEAD = "wanted;country;year;michel;imperforate;title;type;stamps;nominal_eur;michel_price;price_from;max_price;check\n"
ROWS = """yes;Hungary;1960;1686A-1696A;;Rome;set;11;;20.00;;;
yes;Hungary;1960;1686B-1696B;yes;Rome;set;11;;40.00;kosel.com;;
yes;Hungary;1960;Block 30A;;Rome;block;1;;;;;
yes;Finland;1952;399, 401;;Helsinki;set;2;;;;;
yes;Austria;2012;3009;;London;single;1;1.45;;;;
yes;Austria;2016;3280;;Rio;single;1;5.00;;;;
yes;Germany (Bund);1960;332-335;;Rome;set;4;;3.00;kosel.com;;
yes;Germany (GDR);1960;746-749;;Rome;set;4;;1.50;;;
yes;Germany (GDR);1964;1033-1038;;Tokyo;set;6;;;;2.50;
no;France;1968;1610-1614;;Grenoble;set;5;;8.00;;;
yes;USSR;1980;4949-4954;;Moscow;set;6;;8.00;;;
yes;Croatia;1992;Z40-41;;Barcelona;set;2;;8.00;;;
yes;Bulgaria;1984;Block 42B;;Los Angeles;block;1;;40.00;;;
"""
OWN_HEAD = "country;michel;variant;year;title;theme;stamps;perforation;complete;check;note\n"


def files(tmp_path, own="", rows=ROWS):
    (tmp_path / "list.csv").write_text(HEAD + rows, encoding="utf-8")
    (tmp_path / "own.csv").write_text(OWN_HEAD + own, encoding="utf-8")
    return tmp_path / "list.csv", tmp_path / "own.csv"


@pytest.fixture
def match(tmp_path):
    def go(title, price=1.0, categories=(), own="", currency="EUR"):
        sets = load_sets(JOB["nominal_share"], *files(tmp_path, own))[0]
        it = {"itemId": "1", "title": title, "price": {"value": str(price), "currency": currency},
              "buyingOptions": ["FIXED_PRICE"], "categories": [{"categoryId": "1", "categoryName": c} for c in categories]}
        return sets_matches(JOB, CFG, {"1": (it, {None})}, sets, 2026)
    return go


# -- numbers and lists --------------------------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("1686A-1696A", (False, ((1686, 1696),), "a")), ("Block 30B", (True, ((30, 30),), "b")),
    ("399, 401", (False, ((399, 399), (401, 401)), "")), ("4979", (False, ((4979, 4979),), "")),
    ("Z40-41", None), ("Block 28II", None), ("1499-1402", None), ("1A-5B", None), ("1A, 2B", None), ("Block 1, 2", None), ("", None),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected


def test_max_prices(tmp_path):
    got = {(s.country, s.michel): s.max_eur for s in load_sets(0.8, *files(tmp_path))[0]}
    assert got[("Hungary", "1686A-1696A")] == 5.0                    # 25 % of 20
    assert got[("Austria", "3009")] == 1.16 and got[("Austria", "3280")] == 4.0      # 80 % of the nominal
    assert got[("Germany (Bund)", "332-335")] == 1.0                 # 0.75 -> 1 EUR minimum
    assert got[("Germany (GDR)", "746-749")] == 1.5                  # Michel under 2 EUR
    assert got[("Germany (GDR)", "1033-1038")] == 2.5                # the owner's own max price
    assert got[("Hungary", "Block 30A")] is None
    assert ("France", "1610-1614") not in got and ("Croatia", "Z40-41") not in got


def test_shop_prices_have_their_own_share(tmp_path):
    row = "yes;Hungary;1960;{n};;Rome;set;1;{nom};{p};{shop};{top};\n"
    rows = "".join(row.format(n=n, nom=nom, p=p, shop=shop, top=top) for n, nom, p, shop, top in [
        (1, "", "10.00", "freestampcatalogue.com", ""), (2, "", "10.00", "kosel.com", ""), (3, "", "10.00", "", ""),
        (4, "", "1.50", "freestampcatalogue.com", ""), (5, "", "0.70", "freestampcatalogue.com", ""),
        (6, "", "10.00", "freestampcatalogue.com", "3.00"), (7, "2.00", "", "freestampcatalogue.com", "")])
    lst, own = files(tmp_path, rows=rows)
    got = [s.max_eur for s in load_sets(0.8, lst, own, JOB["shop_shares"])[0]]
    assert got == [8.0, 2.5, 2.5, 1.2, 1.0, 3.0, 1.6]
    keys = {load_sets(0.8, lst, own, shares)[2] for shares in (JOB["shop_shares"], None)}
    assert len(keys) == 2                                            # another rule: everything online is searched again


def test_own_max_price_wins_over_the_nominal(tmp_path):
    row = "yes;Austria;2012;3009;;London;single;1;2.00;;;1.90;\n"
    [s] = load_sets(0.8, *files(tmp_path, rows=row))[0]
    assert (s.max_eur, s.source, s.value) == (1.9, "max", 2.0)


def test_low_nominal_gets_the_minimum(tmp_path):
    row = "yes;Austria;2012;3009;;London;single;1;0.62;;;;\n"
    assert load_sets(0.8, *files(tmp_path, rows=row))[0][0].max_eur == 1.0


def test_owned_sets_are_left_out_but_the_other_version_stays(tmp_path):
    def missing(own):
        sets, left, _ = load_sets(0.8, *files(tmp_path, own))
        return {s.michel for s in sets if s.country == "Hungary"}, left["owned"]
    assert missing("Hungary;1686-1696;A;1960;x;Olympics;11;perforated;yes;;\n") == ({"1686B-1696B", "Block 30A"}, 1)
    assert missing("Hungary;1686-1696;B;1960;x;Olympics;11;imperforate;yes;;\n") == ({"1686A-1696A", "Block 30A"}, 1)
    assert missing("Hungary;1686-1690;A;1960;x;Olympics;5;perforated;yes;;\n")[1] == 0      # only a part
    assert missing("Hungary;30;A;1960;x;Olympics;1;perforated;yes;;\n")[1] == 0             # stamp 30 is not Block 30
    assert missing("Bulgaria;1686-1696;A;1960;x;Olympics;11;perforated;yes;;\n")[1] == 0    # other country


def test_state_key_changes_with_the_list_not_with_the_collection(tmp_path):
    key = load_sets(0.8, *files(tmp_path))[2]
    assert load_sets(0.8, *files(tmp_path, "Hungary;1686-1696;A;1960;x;Olympics;11;perforated;yes;;\n"))[2] == key
    assert load_sets(0.8, *files(tmp_path, rows=ROWS.replace("20.00", "24.00")))[2] != key
    assert load_sets(0.8, *files(tmp_path, rows=ROWS.replace("no;France", "yes;France")))[2] != key


# -- country ------------------------------------------------------------------------------------
@pytest.mark.parametrize("title, categories, expected", [
    ("Ungarn 1960 Olympia Rom", [], {"Hungary"}), ("Hungary Olympics", [], {"Hungary"}),
    ("Deutschland DDR 1960", [], {"Germany (GDR)"}), ("DDR 1960 Deutschland", [], {"Germany (GDR)"}),
    ("BRD 1960", [], {"Germany (Bund)"}), ("Berlin 1978 Olympia", [], {"Germany (Berlin)"}),
    ("Deutsches Reich 1936 Olympia Berlin", [], {"German Reich"}), ("Olympia Berlin 1936", [], set()),
    ("Russland 1980 Olympia", [], {"Russia", "USSR"}), ("Andorra franz. Post", [], {"Andorra (French)"}),
    ("Andorra Olympia", [], {"Andorra (French)", "Andorra (Spanish)"}),
    ("Serbien und Montenegro 2004", [], {"Serbia and Montenegro"}), ("Türkisch-Zypern 2004", [], {"Northern Cyprus"}),
    ("Ungarn Olympia Rom Italien", [], {"Hungary"}),                 # the first country counts
    ("Olympia Italien Rom Ungarn", ["Europa", "Ungarn"], {"Hungary"}),       # ... unless the category decides
    ("Olympia Rom", ["Briefmarken", "Europa", "Ungarn"], {"Hungary"}),
    ("Olympia Rom", ["Briefmarken", "Deutschland", "DDR"], {"Germany (GDR)"}),
    ("Olympia Rom", ["Briefmarken", "Motive"], set()), ("Olympia Rom", [], set()),
    ("Rumänien Olympia Grenoble Frankreich", [], set()), ("Guinea Olympia Frankreich", [], set()),
    ("Paraguay Olympia Deutschland", ["Deutschland"], set()),
])
def test_country(title, categories, expected):
    assert country_of(title, categories, EXCLUDED) == expected


def test_every_country_of_the_list_has_names():
    data = json.loads((ROOT / "config" / "olympic_countries.json").read_text(encoding="utf-8"))
    with LIST_F.open(encoding="utf-8", newline="") as f:
        used = {r["country"] for r in csv.DictReader(f, delimiter=";")}
    known = set(data["names"])                                       # also countries the owner took off the list
    assert used <= known and "Spain" in known
    assert all(set(v) | {k} <= known for k, v in data["narrower"].items())
    for c in known:                                                  # each country is found by its first name
        assert c in country_of(data["names"][c][-1].strip("^*").replace("(türk", "(türkisch)"), [], EXCLUDED), c


# -- listings -----------------------------------------------------------------------------------
@pytest.mark.parametrize("title, price, kept", [
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 A postfrisch", 5.0, True),
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 A postfrisch", 5.01, False),
    ("Ungarn 1960 Olympia Rom Mi. 1686-96 **", 5.0, True),                   # no letter = perforated
    ("Ungarn 1960 Olympia Rom Mi. 1686-1695 **", 1.0, False),                # not the complete set
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 gestempelt", 1.0, False),
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 * Falz", 1.0, False),
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696", 1.0, False),                   # no mint word
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 ** Sammlung", 1.0, False),
    ("Ungarn 1960 Olympia Rom Mi. 1686-1696 ** Kleinbogen", 1.0, False),
    ("Ungarn 1960 Olympia Rom Satz **", 1.0, False),                         # no number
    ("Olympia Rom 1960 Mi. 1686-1696 **", 1.0, False),                       # no country
    ("Bulgarien 1960 Olympia Rom Mi. 1686-1696 **", 1.0, False),             # number of another country
    ("Ungarn Olympia Mi. 1686-1696 **", 5.0, True),                          # no year: the number decides
    ("Ungarn 1964 Olympia Mi. 1686-1696 **", 5.0, True),                     # Games up to 4 years later
    ("Ungarn 1959 Olympia Mi. 1686-1696 **", 5.0, True), ("Ungarn 1958 Olympia Mi. 1686-1696 **", 5.0, False),
    ("Ungarn 1965 Olympia Mi. 1686-1696 **", 5.0, False),
    ("Österreich 2012 Olympia London Mi. 3009 **", 1.16, True), ("Österreich 2012 Olympia London Mi. 3009 **", 1.17, False),
    ("Russland 1980 Olympia Mi. 4949-4954 **", 2.0, True),                   # sellers write Russland for the USSR
])
def test_rules(match, title, price, kept):
    assert bool(match(title, price)) is kept


@pytest.mark.parametrize("title, version", [
    ("Mi. 1686-1696 **", "A"), ("Mi. 1686A-1696A **", "A"), ("Mi. 1686-1696 B **", "B"), ("Mi. 1686-1696 ** ungezähnt", "B"),
    ("Mi. 1686-1696 B ** geschnitten", "B"), ("Mi. 1686-1696 A ** ungezähnt", None), ("Mi. 1686-1696 C **", None),
])
def test_perforated_and_imperforate_are_different_sets(match, title, version):
    out = match("Ungarn 1960 Olympia " + title)
    assert [("1686B" in m["hits"][0]) for m in out] == ([] if version is None else [version == "B"])


def test_letter_of_the_list_is_enough_without_the_word_imperforate(match):
    assert match("Bulgarien 1984 Olympia Block 42 B **") and not match("Bulgarien 1984 Olympia Block 42 **")
    assert not match("Bulgarien 1984 Olympia Block 42 A **")


def test_title_letter_when_the_list_has_none(match):
    assert match("DDR 1960 Olympia Mi. 746-749 A **") and not match("DDR 1960 Olympia Mi. 746-749 B **")
    assert not match("DDR 1960 Olympia Mi. 746-749 ** ungezähnt") and not match("DDR 1960 Olympia Mi. 746-749 A ** ungezähnt")


def test_set_with_a_gap_needs_all_parts_and_nothing_else(match):
    assert match("Finnland 1952 Olympia Mi. 399, 401 **")
    assert not match("Finnland 1952 Olympia Mi. 399 **") and not match("Finnland 1952 Olympia Mi. 399-401 **")


def test_block_is_not_a_stamp_number(match):
    assert match("Ungarn 1960 Olympia Block 30 **") and not match("Ungarn 1960 Olympia Mi. 30 **")


def test_other_currency_is_left_out(match):
    assert not match("Ungarn 1960 Olympia Mi. 1686-1696 **", 1.0, currency="USD")


def test_set_without_price_shows_the_michel_price_it_needs(match):
    [m] = match("Ungarn 1960 Olympia Block 30 A **", 3.5)
    assert m["theme"] == UNPRICED and "Hungary 1960 · Block 30A · Rome · good if Michel is 14.00 € or more" in m["hits"][0]
    assert match("Ungarn 1960 Olympia Block 30 A **", 5.0) and not match("Ungarn 1960 Olympia Block 30 A **", 5.01)
    assert needed_michel(1.0) == "at or under your 1 € minimum: always fine" and "4.04 €" in needed_michel(1.01)


@pytest.mark.parametrize("title, text", [
    ("Ungarn 1960 Olympia Mi. 1686-1696 **", "Hungary 1960 · 1686A-1696A · Rome · Michel 20.00 € · max 5.00 €"),
    ("Ungarn 1960 Olympia Mi. 1686-1696 B **", "1686B-1696B imperforate · Rome · kosel.com price 40.00 € · max 10.00 €"),
    ("Österreich 2012 Olympia Mi. 3009 **", "3009 · London · nominal 1.45 € · max 1.16 €"),
    ("DDR 1964 Olympia Mi. 1033-1038 **", "1033-1038 · Tokyo · max 2.50 €"),
])
def test_email_line_says_where_the_price_comes_from(match, title, text):
    [m] = match(title)
    assert m["theme"] == PRICED and text in m["hits"][0]


def test_priced_listing_too_expensive_is_not_shown_as_unpriced(match):
    [m] = match("Ungarn 1960 Olympia Mi. 1686-1696 + Block 30 **", 4.0)      # set and block together
    assert m["theme"] == PRICED and len(m["hits"]) == 1
    assert not match("DDR 1960 Olympia Mi. 746-749 **", 2.0)


def test_priced_first_then_by_country_and_price(tmp_path):
    sets = load_sets(0.8, *files(tmp_path))[0]
    titles = [("a", "Ungarn 1960 Olympia Block 30 **", 1), ("b", "Ungarn Olympia Mi. 1686-1696 **", 4),
              ("c", "Ungarn Olympia Mi. 1686-1696 **", 3), ("d", "DDR Olympia Mi. 746-749 **", 1.5)]
    found = {i: ({"itemId": i, "title": t, "price": {"value": str(p), "currency": "EUR"}}, {None}) for i, t, p in titles}
    assert [m["item_id"] for m in sets_matches(JOB, CFG, found, sets, 2026)] == ["d", "c", "b", "a"]


def test_log_has_reasons_and_categories_but_no_titles(match, caplog):
    caplog.set_level("INFO")
    match("Olympia Geheimtitel Mi. 1686-1696 **", categories=["Briefmarken", "Motive", "Olympische Spiele"])
    assert "1 country not clear" in caplog.text and "1 Motive > Olympische Spiele" in caplog.text
    assert "Geheimtitel" not in caplog.text


def test_roman_version_number_apart_from_the_number(tmp_path):
    rows = "yes;Russia;2014;Block 198I;;Sochi;block;1;;8.00;;;\nyes;Russia;2014;Block 198;;Sochi;block;1;;4.00;;;\n"
    sets = load_sets(0.8, *files(tmp_path, rows=rows))[0]

    def found(title):
        it = {"itemId": "1", "title": title, "price": {"value": "1", "currency": "EUR"}}
        return [m["hits"][0].split(" · ")[1] for m in sets_matches(JOB, CFG, {"1": (it, {None})}, sets, 2026)]
    assert found("Russland 2014 Olympia Block 198 I **") == ["Block 198I"]
    assert found("Russland 2014 Olympia Block 198 **") == ["Block 198"]
    assert found("Russland 2014 Olympia Block 198 II **") == []
    assert found("Russland 2014 Olympia Block 198 In Folie **") == ["Block 198"]


# -- the job ------------------------------------------------------------------------------------
def test_searches_all_stamps_and_everything_again_only_after_a_list_change(monkeypatch, tmp_path):
    lst, own = files(tmp_path, rows=ROWS.replace("40.00;kosel.com", "40.00;freestampcatalogue.com"))
    monkeypatch.setattr(setlist, "COLLECTION_F", own)
    mine = dict(JOB, list=str(lst))
    job, sets, [key] = sets_job(mine, [])
    [s] = job["searches"]
    assert s["category_ids"] == "260" and s["first"] is True and len(sets) == 11
    assert s["queries"][0] == "Olympia (postfrisch, MNH, mint, ungebraucht)" and len(s["queries"]) == 7
    assert [x.max_eur for x in sets if x.michel == "1686B-1696B"] == [32.0]      # 80 % of the shop price
    assert sets_job(mine, [key])[0]["searches"][0]["first"] is False


def test_whole_run_sends_one_email_and_reads_up_to_50_pages():
    title = "Bund 1960 Olympia Rom Mi. 332-335 postfrisch"
    created = "2026-12-22T07:00:00.000Z"

    class Ebay:
        calls = []

        def post(self, url, **k):
            return type("R", (), {"status_code": 200, "json": lambda s: {"access_token": "T"}})()

        def get(self, url, **k):
            p = k["params"]
            self.calls.append(p)
            data = {"total": 99999, "next": "x", "itemSummaries": [
                {"itemId": "v1|1|0", "title": title, "price": {"value": "0.90", "currency": "EUR"},
                 "itemCreationDate": created, "itemWebUrl": "https://www.ebay.at/itm/1"}]}
            return type("R", (), {"status_code": 200, "json": lambda s: data})()
    mails, ebay = [], Ebay()
    env = {"EBAY_CLIENT_ID": "I", "EBAY_CLIENT_SECRET": "S", "FORCE_RUN": "1", "JOB": "olympic"}
    now = datetime(2026, 12, 22, 9, 5, tzinfo=timezone.utc)
    args = dict(now=now, env=env, session=ebay, sender=lambda s, h, c: mails.append((s, h)) or True)
    assert scan.main(**args) == 0
    assert len(ebay.calls) == 7 * 50 and {c["category_ids"] for c in ebay.calls} == {"260"}
    [(subject, html)] = mails
    assert subject == "[STAMPS] Olympic sets you do not have (Europe): 1 new match(es)"
    assert PRICED in html and "kosel.com price 3.00" in html and "up to 5.00 €" in html
    run = state.load_runs(state.RUNS_F)["jobs"]["olympic"]["runs"][0]
    assert run["status"] == "ok" and run["entries"] > 1000 and run["searched"][0].startswith("list:")
    ebay.calls.clear()
    scan.main(**args)
    assert len(ebay.calls) == 7                                      # list unchanged: only listings since the last run
    assert len(mails) == 1                                           # the same listing: once


# -- the real list ------------------------------------------------------------------------------
def test_real_list_is_usable():
    with LIST_F.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)
    assert ";".join(reader.fieldnames) + "\n" == HEAD
    seen = set()
    for r in rows:
        name = f"{r['country']} {r['michel']}"
        assert None not in r and None not in r.values(), name
        assert r["wanted"] in {"yes", "no"} and r["imperforate"] in {"yes", ""} and 1896 <= int(r["year"]) <= 2026, name
        assert not r["nominal_eur"] or (int(r["year"]) >= 2002 and not r["michel_price"]), name
        assert bool(r["price_from"]) <= bool(r["michel_price"]), name
        assert r["country"] not in {"Romania", "Belgium"}, name
        key = (r["country"], r["michel"], r["imperforate"])
        assert key not in seen, f"{name}: twice"
        seen.add(key)
        assert all(re.fullmatch(r"\d+(\.\d+)?|", r[c]) for c in ("nominal_eur", "michel_price", "max_price")), f"{name}: price"
    sets, left, _ = load_sets(JOB["nominal_share"], LIST_F, shop_shares=JOB["shop_shares"])
    assert (left["number cannot be searched"], left["not wanted"], left["owned"]) == (6, 2, 7)
    top = {(s.country, s.michel): s.max_eur for s in sets}
    assert top[("Albania", "Block 26A")] == 7.5 and top[("Hungary", "1686B-1696B")] == 9.6    # 25 % Michel, 80 % shop
    assert all(s.max_eur is None or s.max_eur >= 1.0 for s in sets)
    assert load_collection()[("USSR", False, True)] >= {2932, 2937}
    ussr = [s for s in sets if s.country == "USSR" and s.michel == "2932A-2937A"]
    assert len(ussr) == 1                                            # the owner has only the imperforate one
