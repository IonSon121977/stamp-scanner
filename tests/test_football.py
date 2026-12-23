"""Job "football": sets of data/football/world.csv the owner does not have. Titles are invented in ebay.at style."""

import csv
import hashlib
import json
import re
from datetime import datetime, timezone

import pytest

import scan
from conftest import ROOT, check_price_rules, price_readable
from sslib.countries import country_of_worldwide
from sslib.setlist import load_sets, parse_number, sets_job, sets_matches
from sslib.theme import compile_rules

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "football")
OLYMPIC = next(j for j in CFG["jobs"] if j["name"] == "olympic")
EXCLUDED = compile_rules(CFG).countries
HEAD = "wanted;country;year;michel;imperforate;title;type;stamps;nominal_eur;michel_price;price_from;max_price;check\n"
OWN_HEAD = "country;michel;variant;year;title;theme;stamps;perforation;complete;check;note\n"
ROWS = """yes;Albania;1970;1418A-1424A;;World Cup;set;7;;4.50;;;
yes;Albania;1970;1418B-1424B;yes;World Cup;set;7;;12.00;;;
yes;Albania;1962;678-681;yes;World Cup;set;4;;40.00;;;
yes;Albania;1962;Block 12;yes;World Cup;block;1;;40.00;;;
yes;Argentina;1978;1326-1330;;World Cup;set;5;;3.50;;;
yes;Argentina;1978;Block 20;;World Cup;block;1;;4.00;;;
yes;Ajman-Manama;1968;A 106 A-F 106 A;;Players;set;6;;11.00;;;
yes;Ajman-Manama;1968;A 106 B-F 106 B;yes;Players;set;6;;11.00;;;
yes;Ajman-Manama;1968;Block A 10 A;;Players;block;1;;4.00;;;
yes;Ajman-Manama;1968;Block B 10 A;;Players;block;1;;4.00;;;
yes;Ajman-Manama;1968;Block B 10 B;yes;Players;block;1;;4.00;;;
"""


def found_in(tmp_path, title, price=1.0, categories=(), own="", job=JOB):
    (tmp_path / "list.csv").write_text(HEAD + ROWS, encoding="utf-8")
    (tmp_path / "own.csv").write_text(OWN_HEAD + own, encoding="utf-8")
    sets = load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv")[0]
    it = {"itemId": "1", "title": title, "price": {"value": str(price), "currency": "EUR"},
          "categories": [{"categoryId": "1", "categoryName": c} for c in categories]}
    return [h.split(" · ")[1].replace(" imperforate", "") for m in sets_matches(job, CFG, {"1": (it, {None})}, sets, 2026)
            for h in m["hits"]]


# -- country: titles often name the host of the World Cup ----------------------------------------
@pytest.mark.parametrize("title, categories, expected", [
    ("Albanien 1970 Fußball WM Mexiko", [], {"Albania"}), ("Fußball WM 1970 Mexiko Albanien", [], {"Albania"}),
    ("Fußball-Weltmeisterschaft Argentinien 1978 Ungarn", [], {"Hungary"}), ("WM 78 in Argentinien, Ungarn", [], {"Hungary"}),
    ("World Cup Soccer Argentina Hungary 1978", [], {"Hungary"}), ("Argentina 78 Ungarn", [], {"Hungary"}),
    ("Argentinien 1978 Fußball WM", [], {"Argentina"}), ("Fußball WM Argentinien 1978", [], {"Argentina"}),
    ("Fußball WM Argentinien 1978", ["Ungarn"], {"Hungary"}), ("Fußball WM 1978", ["Argentinien"], {"Argentina"}),
    ("Fußball WM 1978", ["Motive", "Fußball"], set()), ("EM 1996 England Albanien", [], {"Albania"}),
    ("Argentinien Fußball Italien", [], {"Argentina"}), ("Italien Fußball Argentinien", ["Argentinien"], {"Argentina"}),
    ("Paraguay Fußball WM Argentinien 1978", [], set()), ("Mexiko 1978 Fußball WM Argentinien", [], set()),
    ("Guinea 1978 WM Argentinien", [], set()), ("Rumänien Fußball Albanien", [], set()), ("Fujeira Fußball Ajman", [], set()),
    ("Ajman 1968 Fußball", [], {"Ajman"}), ("Ajman - Manama 1968 Fußball", [], {"Ajman-Manama"}),
    ("Manama 1968 Fußball", [], {"Ajman-Manama"}), ("Ajman Fußball Manama", [], {"Ajman-Manama"}),
    ("Aden 1966 Fußball", [], {"Aden (Kathiri)", "Aden (Qu'aiti)", "Aden (Upper Yafa)"}),
    ("Aden 1966 Fußball Kathiri State", [], {"Aden (Kathiri)"}), ("Baden Fußball", [], set()),
    ("Cook Islands Aitutaki 1981", [], {"Aitutaki"}), ("Ägäische Inseln Italien 1934", [], {"Aegean Islands"}),
    ("Italien Ägäis 1934", [], {"Aegean Islands"}), ("Ägypten Fußball", [], {"Egypt"}),
    ("Fußball WM 2002 Japan Südkorea Kroatien", [], {"Croatia"}), ("WM 2002 Südkorea / Japan Kroatien", [], {"Croatia"}),
    ("Fußball EM 2000 Belgien und Niederlande Kroatien", [], {"Croatia"}), ("EM 2008 Österreich & Schweiz Kroatien", [], {"Croatia"}),
    ("Fußball EM 2012 Polen, Ukraine Kroatien", [], {"Croatia"}), ("Südkorea 2002 Fußball WM Japan", [], {"South Korea"}),
    ("Fußball WM 2002 Japan Südkorea", [], {"Japan", "South Korea"}), ("Fußball WM 2002 Japan Südkorea", ["Korea"], {"South Korea"}),
    ("Fußball WM 2002 Japan Kroatien", [], {"Croatia"}), ("Fußball WM Mexiko 1986 Südkorea", [], {"South Korea"}),
    ("Fußball WM Spanien 1982 Japan Südkorea", [], {"Japan"}), ("Fußball WM Japan 2002 postfrisch Südkorea", [], {"South Korea"}),
    ("Nordkorea Fußball WM", [], set()), ("Korea DPR Fußball", [], set()), ("Laos 1985 Fußball", [], {"Laos"}),
    ("Komoren 1978 WM Argentinien", [], {"Comoros"}), ("Jemen 1970 Fußball", [], {"Yemen (North)", "Yemen (Republic)"}),
    ("YAR Jemen 1970 Fußball", [], {"Yemen (North)"}), ("Königreich Jemen Fußball", [], set()),
    ("Jungferninseln Fußball WM Italien 1990", [], {"British Virgin Islands"}), ("Jugoslawien 2004 FIFA", [], {"Yugoslavia", "Serbia and Montenegro"}), ("Serbien und Montenegro Fußball", [], {"Serbia and Montenegro"}),
    ("Ungarn 70-74 Fußball Italien", [], {"Hungary"}),
    ("Belgien 2018 Fußball WM Russland", [], {"Belgium"}), ("Bund 2014 Fußball Weltmeister", [], {"Germany (Bund)"}),
    ("Frankreich 2016 Fußball EM", [], {"France"}), ("Italien 2021 Fußball Inter Mailand", [], {"Italy"}),
    ("Großbritannien 2022 Fußball FA Cup", [], {"Great Britain"}), ("Portugal Block 398 Fußball Europameister", [], {"Portugal"}),
    ("Tschechien 2013 Fußballer Bican", [], {"Czech Republic"}),
])
def test_country(title, categories, expected):
    assert country_of_worldwide(title, categories, EXCLUDED) == expected


def test_every_country_of_the_list_is_found_by_its_last_name():
    names = json.loads((ROOT / "config" / "football_countries.json").read_text(encoding="utf-8"))["names"]
    more = json.loads((ROOT / "config" / "olympic_countries.json").read_text(encoding="utf-8"))["names"]
    with (ROOT / JOB["list"]).open(encoding="utf-8-sig", newline="") as f:
        used = {r["country"] for r in csv.DictReader(f, delimiter=";")}
    assert used                                                      # the owner edits the list: no fixed number of countries
    for c in used:
        word = {**more, **names}[c][-1].rstrip("*")
        assert c in country_of_worldwide(f"{word} 1970 Fußball", [], EXCLUDED), c


# -- numbers with a letter in front --------------------------------------------------------------
def test_parse_letter_in_front():
    six = tuple((n * 100000 + 106,) * 2 for n in range(1, 7))
    assert parse_number("A 106 A-F 106 A") == (False, six, "a") and parse_number("A 106-F 106") == (False, six, "")
    assert parse_number("Block B 10 A") == (True, ((200010, 200010),), "a")
    for bad in ("A 106-F 107", "F 106-A 106", "A 106 A-F 106 B"):
        assert parse_number(bad) is None


@pytest.mark.parametrize("title, expected", [
    ("Mi. A 106-F 106 **", ["A 106 A-F 106 A"]), ("Mi.Nr. A106-F106 A **", ["A 106 A-F 106 A"]),
    ("Mi. A 106 - F 106 B **", ["A 106 B-F 106 B"]), ("Mi. A 106-F 106 ** ungezähnt", ["A 106 B-F 106 B"]),
    ("Mi. A 106-E 106 **", []), ("Mi. A 106 **", []), ("Mi. 106 **", []),
    ("Block A 10 A **", ["Block A 10 A"]), ("Bl. A10 **", ["Block A 10 A"]), ("Block B 10 A **", ["Block B 10 A"]),
    ("Block B 10 B **", ["Block B 10 B"]), ("Block 10 A **", []), ("Block 10 **", []), ("Mi. B 10 **", []),
    ("Block A 10-12 **", []),
])
def test_letter_in_front_in_a_title(tmp_path, title, expected):
    assert found_in(tmp_path, "Manama 1968 Fußball " + title) == expected


def test_owned_set_with_a_letter_in_front_is_left_out(tmp_path):
    own = "Ajman-Manama;A 106-F 106;A;1968;x;Football;6;perforated;yes;;\n"
    assert found_in(tmp_path, "Manama 1968 Fußball Mi. A 106-F 106 **", own=own) == []
    assert found_in(tmp_path, "Manama 1968 Fußball Mi. A 106-F 106 B **", own=own) == ["A 106 B-F 106 B"]


# -- version, price ------------------------------------------------------------------------------
def test_set_that_exists_only_imperforate_needs_no_word(tmp_path):
    assert found_in(tmp_path, "Albanien 1962 Fußball WM Chile Block 12 **") == ["Block 12"]
    assert found_in(tmp_path, "Albanien 1962 WM Mi. 678-681 ** ungezähnt") == ["678-681"]
    assert found_in(tmp_path, "Albanien 1962 WM Block 12 A **") == []
    assert found_in(tmp_path, "Albanien 1970 WM Mi. 1418-1424 **") == ["1418A-1424A"]        # both versions exist
    assert found_in(tmp_path, "Albanien 1970 WM Mi. 1418-1424 ** ungezähnt") == ["1418B-1424B"]


def test_price_and_owned(tmp_path):
    title = "Fußball WM 1978 Argentinien Mi. 1326-1330 postfrisch"
    assert found_in(tmp_path, title) == ["1326-1330"] and found_in(tmp_path, title, 1.01) == []   # 25 % of 3.50 -> 1 EUR
    assert found_in(tmp_path, title, own="Argentina;1326-1330;;1978;x;Football;5;perforated;yes;;\n") == []
    assert found_in(tmp_path, title, categories=["Ungarn"]) == []


def test_only_the_football_job_knows_host_countries(tmp_path):
    title = "Fußball WM Argentinien 1978 Albanien Mi. 1418-1424 **".replace("1978 ", "")
    assert found_in(tmp_path, title) == ["1418A-1424A"] and found_in(tmp_path, title, job=OLYMPIC) == []


def test_shop_prices_and_the_email_limit(tmp_path):
    """Owner, 23 Dec 2026: 60 % of a shop price (kosel.com: 25 %), and no listing over 6 EUR in the e-mail."""
    rows = [("1", "", "4.00", "briefmarkenwelt-geier.de", ""), ("2", "", "4.00", "freestampcatalogue.com", ""),
            ("3", "", "8.00", "kosel.com", ""), ("4", "", "8.00", "", ""), ("5", "5.00", "9.00", "any.shop", ""),
            ("6", "", "24.45", "any.shop", ""), ("7", "", "", "", "20")]
    (tmp_path / "list.csv").write_text(HEAD + "".join(
        f"yes;Albania;2020;{n};;x;single;1;{face};{price};{shop};{top};\n" for n, face, price, shop, top in rows), encoding="utf-8")
    (tmp_path / "own.csv").write_text(OWN_HEAD, encoding="utf-8")
    sets = load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv", JOB["shop_shares"])[0]
    assert [s.max_eur for s in sets] == [2.4, 2.4, 2.0, 2.0, 4.0, 14.67, 20.0]

    def sent(number, price, job=JOB):
        it = {"itemId": "1", "title": f"Albanien 2020 Fußball Mi. {number} **", "price": {"value": str(price), "currency": "EUR"}}
        return len(sets_matches(job, CFG, {"1": (it, {None})}, sets, 2026))
    assert [sent(6, 6.0), sent(6, 6.01), sent(7, 6.0), sent(7, 6.01), sent(1, 2.41)] == [1, 0, 1, 0, 0]
    assert sent(6, 14.0, {k: v for k, v in JOB.items() if k != "email_max_eur"}) == 1          # no limit in the config


def test_another_email_limit_searches_everything_again(tmp_path):
    (tmp_path / "list.csv").write_text(HEAD + ROWS, encoding="utf-8")
    job = dict(JOB, list=str(tmp_path / "list.csv"))
    key = sets_job(job, [])[2]
    assert sets_job(job, key)[0]["searches"][0]["first"] is False
    assert sets_job(dict(job, email_max_eur=8.0), key)[0]["searches"][0]["first"] is True


# -- the job -------------------------------------------------------------------------------------
def test_whole_run_searches_football_words_only():
    class Ebay:
        calls = []

        def post(self, url, **k):
            return type("R", (), {"status_code": 200, "json": lambda s: {"access_token": "T"}})()

        def get(self, url, **k):
            self.calls.append(k["params"])
            items = [{"itemId": f"v1|{i}|0", "title": t, "price": {"value": "1.00", "currency": "EUR"},
                      "itemCreationDate": "2026-12-23T07:00:00.000Z", "itemWebUrl": f"https://www.ebay.at/itm/{i}"}
                     for i, t in enumerate(["Albanien 1973 Fußball WM Mi. 1648-1655 postfrisch",
                                            "Albanien 1964 Olympia Tokio Mi. 859-868 postfrisch"])]
            return type("R", (), {"status_code": 200, "json": lambda s: {"total": 2, "itemSummaries": items}})()
    mails, ebay = [], Ebay()
    env = {"EBAY_CLIENT_ID": "I", "EBAY_CLIENT_SECRET": "S", "FORCE_RUN": "1", "JOB": "football"}
    assert scan.main(now=datetime(2026, 12, 23, 9, 20, tzinfo=timezone.utc), env=env, session=ebay,
                     sender=lambda s, h, c: mails.append((s, h)) or True) == 0
    assert [c["q"].split(" (")[0] for c in ebay.calls] == JOB["search_words"]
    [(subject, html)] = mails
    assert subject == "[STAMPS] Football sets you do not have: 1 new match(es)"
    assert "Only listings up to 6.00 €." in html
    assert "1648-1655 · World Cup Germany 1974 · Michel 4.50 € · max 1.12 €" in html and "Tokio" not in html


def test_only_imperforate_rows_make_the_next_run_search_everything_again(tmp_path):
    (tmp_path / "own.csv").write_text(OWN_HEAD, encoding="utf-8")
    keys = set()
    for number in ("Block 12", "Block 12B"):
        (tmp_path / "list.csv").write_text(HEAD + f"yes;Albania;1962;{number};yes;x;block;1;;40.00;;;\n", encoding="utf-8")
        sets, _, key = load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv")
        rows = [["Albania", number, True, 10.0]]
        keys.add(key == "list:" + hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12])
    assert keys == {True, False}                                     # only the row without a letter got a new key


# -- the real list -------------------------------------------------------------------------------
def test_real_list_is_usable_and_football_only():
    with (ROOT / JOB["list"]).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)
    assert ";".join(reader.fieldnames) + "\n" == HEAD
    seen = set()
    for r in rows:
        name = f"{r['country']} {r['michel']}"
        assert None not in r and None not in r.values(), name
        assert r["wanted"] in {"yes", "no"} and r["imperforate"] in {"yes", ""} and 1930 <= int(r["year"]) <= 2026, name
        assert not re.search("olymp|spartakiad", r["title"], re.I), f"{name}: football only"
        assert (r["country"], r["michel"]) not in seen, f"{name}: twice"
        seen.add((r["country"], r["michel"]))
        assert all(price_readable(r[c]) for c in ("nominal_eur", "michel_price", "max_price")), f"{name}: price"
        block, ranges, _ = parse_number(r["michel"])
        assert r["type"] == ("block" if block else "single" if r["stamps"] == "1" else "set"), name
        assert int(r["stamps"]) == sum(b - a + 1 for a, b in ranges), f"{name}: stamps"
    with (ROOT / OLYMPIC["list"]).open(encoding="utf-8-sig", newline="") as f:
        olympic = {(r["country"], r["michel"]) for r in csv.DictReader(f, delimiter=";")}
    assert not seen & olympic                                        # no set is e-mailed by both jobs
    sets, left, _ = load_sets(JOB["nominal_share"], ROOT / JOB["list"], ROOT / "data" / "collection" / "my_collection.csv",
                              shop_shares=JOB["shop_shares"])
    assert left["number cannot be searched"] == 0 and sets
    check_price_rules(sets, other_shops=0.6)
