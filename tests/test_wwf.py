"""Job "wwf": sets of data/wwf/wwf.csv (from the owner's Excel). Titles are invented in ebay.at style."""

import csv
import json
from datetime import datetime, timezone

import pytest

import scan
from conftest import ROOT, SET_HEAD, price_readable
from sslib.countries import OTHER, FOOTBALL_F, NAMES_F, WWF_F, _worldwide, country_of_worldwide
from sslib.setlist import BY_YEAR, PRICED, UNPRICED, load_sets, parse_number, sets_matches
from sslib.theme import compile_rules

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "wwf")
FOOTBALL = next(j for j in CFG["jobs"] if j["name"] == "football")
EXCLUDED = compile_rules(CFG).countries
ROWS = """yes;Sierra Leone;1983;713-716;;Chimpanzee;set;4;;12.00;WWF list;;
yes;Palau;1983;20-23;;Whales;sheet;4;;5.00;WWF list;;
yes;Netherlands;1984;1257;;Giant Panda;single;1;;1.00;WWF list;;
yes;Romania;1984;4104-4107;;Pelican;set;4;;1.90;WWF list;;
yes;Uganda;1983;361-364;;African Elephant;set;4;;19.00;WWF list;;
yes;Grenada;2014;6866-6869;;Whitetip Shark;set;4;;;;;
yes;Fiji;2004;Block 45;;Pacific Tunas;block;1;;7.00;WWF list;;
yes;Kyrgyzstan;2014;785A-788A;;Vulture;set;4;;8.00;WWF list;;
yes;Estonia;2010;;;;set;;;8.00;WWF list;;
yes;Belarus;2010;;;Snaketail;sheet;;;2.90;WWF list;;
yes;Togo;2013;;;;set;;;;;;
yes;Fiji;2010;;;;set;;;6.70;WWF list;;
"""


def load(tmp_path, rows=ROWS, own="", job=JOB):
    (tmp_path / "list.csv").write_text(SET_HEAD + rows, encoding="utf-8")
    (tmp_path / "own.csv").write_text("country;michel;perforation\n" + own, encoding="utf-8")
    return load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv", job["shop_shares"], job["price_share"], job["match_by_year"])


def match(sets, title, price=1.0, categories=(), job=JOB):
    it = {"itemId": "1", "title": title, "price": {"value": str(price), "currency": "EUR"},
          "categories": [{"categoryName": c} for c in categories]}
    return sets_matches(job, CFG, {"1": (it, {None})}, sets, 2026)


def test_max_price_is_25_percent_but_at_least_1_euro(tmp_path):
    """Owner, 23 Dec 2026. Unlike the other lists, a price under 2 EUR is not the max price itself (Romania 1.90 -> 1)."""
    sets, left, _ = load(tmp_path)
    assert [s.max_eur for s in sets] == [3.0, 1.25, 1.0, 1.0, 4.75, None, 1.75, 2.0, 2.0, 1.0, None, 1.68] and not left
    own_max = load(tmp_path, "yes;Palau;1983;20-23;;x;set;4;;50.00;WWF list;3;\n")[0]
    assert own_max[0].max_eur == 3.0                                  # the owner's own max price wins


@pytest.mark.parametrize("title, price, found", [
    ("WWF Sierra Leone 1983 Schimpansen Mi. 713-716 postfrisch", 3.0, True),
    ("WWF Sierra Leone 1983 Schimpansen Mi. 713-716 postfrisch", 3.01, False),
    ("Sierra Leone 1983 Schimpansen MiNr. 713/16 **", 3.0, True),              # with a number WWF need not be in the title
    ("WWF Sierra Leone 1983 Mi. 713-716 gestempelt", 1.0, False),
    ("WWF Sierra Leone 1983 Mi. 713-715 postfrisch", 1.0, False),              # not complete
    ("WWF Sierra Leone 1983 Schimpansen postfrisch", 1.0, False),              # row has a number, title has none
    ("WWF Uganda 1983 Elefanten Mi. 361-364 **", 4.75, True),                  # mass-issue country, but in the list
    ("WWF Uganda 1983 Elefanten Mi. 361-364 ** Maximumkarten", 1.0, False),
    ("WWF Uganda 1983 Elefanten Mi. 361-364 ** 4 MK", 1.0, False),
    ("WWF Uganda 1983 Mi. 361-364 ** Kleinbogen", 1.0, False),                 # T = set
    ("WWF Palau 1983 Wale Mi. 20-23 ** Kleinbogen", 1.25, True),               # MS = mini sheet
    ("WWF Palau 1983 Wale Mi. 20-23 **", 1.25, True),                          # ... the normal set too
    ("WWF Fidschi 2004 Block 45 postfrisch", 1.75, True),
    ("WWF Kirgisien 2014 Geier Mi. 785-788 postfrisch", 2.0, True),
    ("WWF Kirgisien 2014 Geier Mi. 785A-788A postfrisch", 2.0, True),
    ("WWF Kirgisien 2014 Geier Mi. 785B-788B postfrisch", 2.0, False),
    ("WWF Grenada 2014 Haie Mi. 6866-6869 postfrisch", 5.0, True),             # no price in the list: up to 5 EUR
    ("WWF Grenada 2014 Haie Mi. 6866-6869 postfrisch", 5.01, False),
    # rows without a Michel number: country + year + WWF
    ("WWF Estland 2010 4 Werte postfrisch", 2.0, True),
    ("WWF Estland 2010 4 Werte postfrisch", 2.01, False),
    ("World Wildlife Fund Estland 2010 postfrisch", 2.0, True),
    ("WWF Estland 2010 Mi. 660-663 postfrisch", 2.0, True),                    # a number we do not know: still shown
    ("Estland 2010 Tiere postfrisch", 1.0, False),                             # no WWF
    ("Estland 2010 Mi. 660-663 postfrisch", 1.0, False),
    ("WWF Estland 2011 postfrisch", 1.0, False),
    ("WWF Estland postfrisch", 1.0, False),
    ("WWF Estland 1961-2010 postfrisch", 1.0, False),                          # more than one year: not clear
    ("WWF Estland 2010 ungezähnt postfrisch", 1.0, False),
    ("WWF Lettland 2010 postfrisch", 1.0, False),
    ("WWF Estland 2010 Kleinbogen postfrisch", 1.0, False),
    ("WWF Weißrussland 2010 Kleinbogen postfrisch", 1.0, True),
    ("WWF Weißrussland 2010 Sammlung postfrisch", 1.0, False),
    ("WWF Togo 2013 postfrisch", 5.0, True),
    ("WWF Togo 2013 postfrisch", 5.01, False),
])
def test_matching(tmp_path, title, price, found):
    assert len(match(load(tmp_path)[0], title, price)) == found


def test_sections_and_texts_of_the_email(tmp_path):
    sets = load(tmp_path)[0]
    titles = ["WWF Togo 2013 **", "WWF Grenada 2014 Mi. 6866-6869 **", "WWF Estland 2010 **", "WWF Palau 1983 Mi. 20-23 **"]
    found = {str(i): ({"itemId": str(i), "title": t, "price": {"value": "1", "currency": "EUR"}}, {None}) for i, t in enumerate(titles)}
    rows = sets_matches(JOB, CFG, found, sets, 2026)
    assert [r["theme"] for r in rows] == [PRICED, UNPRICED, BY_YEAR, BY_YEAR]
    text = json.dumps(rows, ensure_ascii=False)
    assert "Palau 1983 · 20-23 · Whales · WWF list price 5.00 € · max 1.25 €" in text and "Estonia 2010 · no number" in text


def test_a_number_with_a_question_mark_is_also_found_by_the_year(tmp_path):
    rows = "yes;Nauru;2008;690-693?;;Frigate Bird;set;4;;6.50;WWF list;;\nyes;Kiribati;2008;900-903;;x;set;4;;6.50;WWF list;;\n"
    [s, sure] = load(tmp_path, rows)[0]
    assert (s.michel, s.by_year, sure.by_year) == ("690-693", True, False)
    def theme(title): return [r["theme"] for r in match([s, sure], title)]
    assert theme("Nauru 2008 Vögel Mi. 690-693 postfrisch") == [PRICED]                 # exact, WWF not needed
    assert theme("WWF Nauru 2008 Fregattvogel postfrisch") == [BY_YEAR]
    assert theme("WWF Nauru 2009 postfrisch") == theme("Nauru 2008 postfrisch") == theme("WWF Kiribati 2008 postfrisch") == []
    football = load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv", {})
    assert football[1]["number cannot be searched"] == 1                                # "?" only in job wwf
    assert load(tmp_path, rows, own="Nauru;690-693;\n")[1] == {"owned": 1}


def test_football_and_olympic_still_need_a_number_and_no_sheet(tmp_path):
    job = {k: v for k, v in JOB.items() if k not in ("match_by_year", "title_words", "exclude_words", "price_share")}
    sets = [s for s in load(tmp_path)[0] if s.country in ("Afghanistan", "Kyrgyzstan", "Italy", "Netherlands", "Estonia")]
    assert match(sets, "WWF Estland 2010 postfrisch", job=job) == []
    assert len(match(sets, "WWF Niederlande 1984 Mi. 1257 postfrisch", job=job)) == 1
    assert match(sets, "WWF Niederlande 1984 Mi. 1257 Kleinbogen postfrisch", job=job) == []
    left = load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv", {})[1]
    assert left["number cannot be searched"] == 4                     # an empty number is only allowed in job wwf


def test_owned_sets_are_left_out_but_never_rows_without_a_number(tmp_path):
    sets, left, _ = load(tmp_path, own="Palau;20-23;\n")
    assert left == {"owned": 1} and len(sets) == 11 and sum(not s.ranges for s in sets) == 4


@pytest.mark.parametrize("title, country", [
    ("WWF Weihnachtsinsel 2010 Fregattvogel", "Christmas Island"), ("Australien Christmas Island WWF 2002", "Christmas Island"),
    ("WWF Island 2011 Gänse", "Iceland"), ("WWF Norfolk Island 2006", "Norfolk Island"), ("Solomon Island WWF 2012", "Solomon Islands"),
    ("WWF Papua-Neuguinea 1988", "Papua New Guinea"), ("WWF Guinea 2000 Affen", "Guinea"), ("WWF Guinea-Bissau 2008", "Guinea-Bissau"),
    ("WWF Äquatorialguinea 1994", "Equatorial Guinea"), ("WWF Cook Inseln Penrhyn 2008", "Penrhyn"), ("WWF Cook Islands 2010", "Cook Islands"),
    ("WWF St. Vincent Bequia 2010", "Bequia"), ("WWF Grenada Grenadinen 2009 Carriacou", "Grenada Grenadines"), ("WWF Grenada 2007", "Grenada"),
    ("WWF Tonga Niuafo'ou 2012", "Niuafo'ou"), ("WWF Portugal Azoren 1990", "Azores"), ("WWF Dominica 1984", "Dominica"),
    ("WWF Dominikanische Republik 1994", "Dominican Republic"), ("WWF Niger 1985", "Niger"), ("WWF Nigeria 1988", "Nigeria"),
    ("WWF Nordkorea 1987 Mandarinente", "North Korea"), ("WWF Südjemen 1987", "South Yemen"), ("WWF Südgeorgien 2012", "South Georgia"),
    ("WWF Georgien 2001", "Georgia"), ("WWF Neuseeland Ross Dependency 1994", "Ross Dependency"), ("WWF Kongo Kinshasa 2002", "Congo (Kinshasa)"),
    ("WWF Kongo Brazzaville 1987", "Congo (Brazzaville)"), ("WWF Ghana 94 Uganda-Grasantilope", "Ghana"), ("WWF Paraguay 1985", "Paraguay"),
    ("WWF Rumänien 1984 Pelikan", "Romania"), ("WWF Seychellen Zil Elwannyen Sesel 1985", "Seychelles: Zil Elwannyen Sesel"),
    ("WWF São Tomé e Principe 2009", "São Tomé and Príncipe"), ("WWF Türkisch-Zypern 2010", "Northern Cyprus"),
    ("WWF St. Kitts 2007", "St. Kitts"), ("WWF Nevis 2009", "Nevis"), ("WWF Finnland Aland 2013", "Åland Islands")])
def test_country_from_the_title(title, country):
    assert country_of_worldwide(title, [], EXCLUDED, wwf=True) == {country}


def test_football_reads_countries_as_before():
    assert country_of_worldwide("Paraguay Fußball 1978", [], EXCLUDED) == set()                          # not in the football list
    assert country_of_worldwide("Kongo 2002 WWF", [], EXCLUDED, wwf=True) == {"Congo (Brazzaville)", "Congo (Kinshasa)"}
    assert country_of_worldwide("WWF 2002", ["Uganda"], EXCLUDED, wwf=True) == {"Uganda"}                 # eBay's category name


def test_whole_run_sends_the_wwf_email():
    class Ebay:
        def post(self, *a, **k):
            return type("R", (), {"status_code": 200, "json": lambda s: {"access_token": "T"}})()

        def get(self, url, params=None, headers=None, timeout=None):
            queries.append(params["q"])
            item = {"itemId": "1", "title": "WWF Sierra Leone 1983 Mi. 713-716 postfrisch", "price": {"value": "2.50", "currency": "EUR"},
                    "itemCreationDate": "2026-12-23T07:00:00.000Z", "itemWebUrl": "https://www.ebay.at/itm/1"}
            return type("R", (), {"status_code": 200, "json": lambda s: {"total": 1, "itemSummaries": [item]}})()
    queries, mails = [], []
    env = {"EBAY_CLIENT_ID": "I", "EBAY_CLIENT_SECRET": "S", "FORCE_RUN": "1", "JOB": "wwf"}
    assert scan.main(now=datetime(2026, 12, 23, 9, 40, tzinfo=timezone.utc), env=env, session=Ebay(),
                     sender=lambda s, h, c: mails.append((s, h)) or True) == 0
    assert queries == ["WWF (postfrisch, MNH, mint, ungebraucht)"]
    assert mails[0][0] == "[STAMPS] WWF sets you do not have: 1 new match(es)" and "max 3.00 €" in mails[0][1]


# -- the real list: readable, whatever the owner changes in it ---------------------------------------
def test_real_list_is_usable():
    with (ROOT / JOB["list"]).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)
    assert ";".join(reader.fieldnames) + "\n" == SET_HEAD
    patterns, seen = _worldwide((NAMES_F, FOOTBALL_F, WWF_F), EXCLUDED.pattern)[0], set()
    known = set().union(*(c for _, c in patterns)) - {OTHER}
    for r in rows:
        name = f"{r['country']} {r['year']} {r['michel']}"
        assert None not in r and None not in r.values(), name
        assert r["country"] in known, f"{name}: add the country to config/wwf_countries.json"
        assert r["wanted"] in {"yes", "no"} and 1961 <= int(r["year"]) <= 2026, name
        assert r["type"] in {"set", "single", "block", "sheet"}, name
        assert not r["michel"] or parse_number(r["michel"].rstrip("?")), f"{name}: number"
        assert all(price_readable(r[c]) for c in ("nominal_eur", "michel_price", "max_price")), f"{name}: price"
        key = (r["country"], r["michel"].rstrip("?") or r["year"])
        assert key not in seen, f"{name}: twice"
        seen.add(key)
    sets, left, _ = load_sets(JOB["nominal_share"], ROOT / JOB["list"], ROOT / "data" / "collection" / "my_collection.csv",
                              price_share=JOB["price_share"], by_year=True)
    assert sets and left["number cannot be searched"] == 0
    for s in sets:
        if s.source == "price":
            assert s.max_eur == pytest.approx(max(1.0, 0.25 * s.value), abs=0.0051), s


def test_every_country_of_the_list_is_found_by_each_of_its_names():
    names = json.loads(WWF_F.read_text(encoding="utf-8"))["names"]
    for country, words in names.items():
        for w in words:
            title = f"WWF {w.rstrip('*')} 1999"
            assert country in country_of_worldwide(title, [], EXCLUDED, wwf=True), title
