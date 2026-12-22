"""Job "newer": sets issued after a country's after_year. Titles are invented in ebay.at style."""

import json

import pytest

from conftest import ROOT
from sslib.newer import is_owned, load_owned, newer_job, newer_matches, read_title, year_queries

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "newer")
BE = {"belgien": {"label": "Belgium", "category_id": "4744", "after_year": 2015}}


def matches(title, price=3.0, owned=(), countries=BE, theme=" Fußball"):
    title += theme
    it = {"itemId": "1", "title": title, "buyingOptions": ["FIXED_PRICE"],
          "price": {"value": str(price), "currency": "EUR"}}
    from sslib.wantlist import parse_michel
    return newer_matches(JOB, CFG, {"1": (it, {"belgien"})}, {"belgien": [parse_michel(o) for o in owned]},
                         countries, 2026)


@pytest.mark.parametrize("title, year, numbers", [
    ("Belgien 2016 Mi. 4600-4603 **", 2016, [(4600, 4603)]),
    ("Belgien Mi. 4600-4603, 2016 **", 2016, [(4600, 4603)]),        # the year after the numbers
    ("Belgien Mi. 2020-2022 postfrisch", None, [(2020, 2022)]),      # numbers of 1980, not a year
    ("Belgien Mi. 2014, 2016 postfrisch", None, [(2014, 2014), (2016, 2016)]),
    ("Belgien 1981 Satz ** 2016", 1981, []),                         # first year; 2016 = catalogue number
    ("Belgien Satz ** 4,2016", None, []),
    ("Belgien Block 250 2019 **", 2019, [(250, 250)]),
])
def test_year_and_numbers_from_the_title(title, year, numbers):
    y, refs = read_title(title, 2026)
    assert y == year and [(r.start, r.end) for r in refs] == numbers


@pytest.mark.parametrize("title, price, kept", [
    ("Belgien 2016 Satz postfrisch", 5.0, True),
    ("Belgien 2016 Satz postfrisch", 5.01, False),
    ("Belgien 2015 Satz postfrisch", 3.0, False),
    ("Belgien 2026 Satz postfrisch", 3.0, True),
    ("Belgien 2027 Satz postfrisch", 3.0, False),                    # in the future: not a year
    ("Belgien Satz postfrisch", 3.0, False),                         # no year, no number
    ("Belgien 2016 Satz gestempelt", 3.0, False),
    ("Belgien 2016 Satz Falz *", 3.0, False),
    ("Belgien 2016 Sammlung Satz postfrisch", 3.0, False),
    ("Belgien 2016 Mi. 4600 postfrisch", 3.0, False),                # single stamp
])
def test_rules(title, price, kept):
    assert bool(matches(title, price)) is kept


def test_owned_sets_are_hidden():
    t = "Belgien 2016 Mi. 4600-4603 postfrisch"
    assert not matches(t, owned=["4600-4603"]) and not matches(t, owned=["4590-4610"])
    assert matches(t, owned=["4600-4602"]) and matches(t, owned=["4600A-4603A"])
    b = "Belgien 2016 Block 250 postfrisch"
    assert not matches(b, owned=["Block 250"]) and matches(b, owned=["250"])
    assert not is_owned([], [])                                      # nothing to compare: never hidden


def test_email_text_names_the_file_and_the_numbers_to_add():
    [m] = matches("Belgien 2016 Mi. 4600A-4603A Block 250 postfrisch")
    assert m["hits"] == ["Football · 2016 · Michel 4600A-4603A, Block 250 · have it? add it to data/owned/belgien.csv"]
    assert m["theme"] == "Belgium"
    [m] = matches("Belgien 2016 Satz postfrisch")
    assert m["theme"] == "Belgium: no Michel number, please check" and "not compared" in m["hits"][0]


def test_after_michel_is_used_only_without_a_year():
    c = {"belgien": dict(BE["belgien"], after_michel=4590)}
    assert matches("Belgien Mi. 4600-4603 postfrisch", countries=c)
    assert not matches("Belgien Mi. 4590-4591 postfrisch", countries=c)
    assert not matches("Belgien Block 4600 postfrisch", countries=c)   # a block number is not a Michel number
    assert not matches("Belgien 1990 Mi. 4600-4603 postfrisch", countries=c)
    assert not matches("Belgien Mi. 4600-4603 postfrisch")           # not set: missed, as agreed


def test_owned_file_with_unreadable_row_and_missing_file(tmp_path):
    (tmp_path / "belgien.csv").write_text("\ufeffmichel;year;title\n4600-4603;2016;x\n;;\nabc;;\n", encoding="utf-8")
    owned, problems = load_owned("belgien", tmp_path)
    assert [(p["start"], p["end"]) for p in owned] == [(4600, 4603)]
    assert problems == ["owned/belgien.csv abc: Michel number not readable"]
    assert load_owned("ungarn", tmp_path) == ([], [])


def test_only_countries_with_a_year_and_a_category_are_searched():
    countries = {**BE, "ungarn": {"label": "Hungary", "category_id": "", "after_year": 2020},
                 "polen": {"label": "Poland", "category_id": "1"},
                 "bosnien": {"label": "Bosnia", "category_id": "4742", "search": "Bosnien", "after_year": 2017}}
    job, _, problems, keys = newer_job(JOB, countries, ["belgien:2015:by-year:themes"], 2018)
    q = JOB["query"]
    assert [(s["category_ids"], s["queries"], s["first"]) for s in job["searches"]] == [
        ("4744", [f"2016 {q}", f"2017 {q}", f"2018 {q}"], False), ("4742", [f"Bosnien 2018 {q}"], True)]
    assert keys == ["belgien:2015:by-year:themes", "bosnien:2017:by-year:themes"] and len(problems) == 1 and "Hungary" in problems[0]


def test_unreadable_owned_row_is_reported_by_the_job(monkeypatch, tmp_path):
    from sslib import newer
    (tmp_path / "belgien.csv").write_text("michel\nabc\n", encoding="utf-8")
    monkeypatch.setattr(newer, "OWNED_DIR", tmp_path)
    assert newer_job(JOB, BE, [])[2] == ["owned/belgien.csv abc: Michel number not readable"]


def test_search_without_a_year_only_with_after_michel():
    assert year_queries({"after_year": 2024}, "Q", 2026) == ["2025 Q", "2026 Q"]
    assert year_queries({"after_year": 2024, "after_michel": 4500}, "Q", 2026) == ["2025 Q", "2026 Q", "Q"]


def test_log_shows_why_listings_were_left_out_but_no_titles(caplog):
    caplog.set_level("INFO")
    matches("Belgien 2016 Satz postfrisch", 9.0)
    assert "result: 1 too expensive" in caplog.text and "Satz" not in caplog.text
    matches("Belgien 2010 Satz postfrisch")
    assert "1 not newer" in caplog.text
    matches("Belgien 2016 Block 250 postfrisch", owned=["Block 250"])
    assert "1 owned" in caplog.text
    matches("Belgien 2016 Satz postfrisch")
    assert "1 match" in caplog.text


@pytest.mark.parametrize("word, theme", [
    ("Fußball-WM", "Football"), ("Voetbal", "Football"), ("FIFA World Cup", "Football"), ("Olympia Rio", "Olympics"),
    ("Jeux Olympiques", "Olympics"), ("Olympische Spelen", "Olympics"),
    ("Tour de France", None), ("Vögel", None), ("", None),
])
def test_only_football_and_olympics(word, theme):
    out = matches("Belgien 2016 Satz postfrisch ", theme=word)
    assert [m["hits"][0].split(" · ")[0] for m in out] == ([theme] if theme else [])


def test_log_counts_other_themes(caplog):
    caplog.set_level("INFO")
    matches("Belgien 2016 Satz postfrisch", 9.0, theme=" Vögel")
    assert "1 not football / Olympics" in caplog.text
