"""Theme jobs (football / Olympic Games). Titles are invented in ebay.at style until real ones exist."""

import json

import pytest

from conftest import ROOT
from sslib.matching import word_re
from sslib.theme import compile_rules, is_set, pick_theme, reject_reason, theme_matches

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
RULES = compile_rules(CFG)
JOBS = {j["name"]: j for j in CFG["jobs"]}


def why(title, price=3.0, countries=True):
    return reject_reason(title, price, 5.0, RULES, countries)


@pytest.mark.parametrize("title", [
    "Ungarn 1966 Fußball-WM England kompletter Satz **",
    "Österreich 1964 Olympische Spiele Innsbruck Satz postfrisch",
    "San Marino 1960 Olympia Rom Serie MNH",
    "DDR 1972 Olympia München Block **",
    "Polen Mi. 1234-1239 Fußball *",
    "BRD 1974 Fussball WM 2 Werte ungebraucht",
    "Italien Olympiade 1960 4v **",
    "Schweiz Bl. 22 Olympia **",
    "België 2016 Olympia Blok postfrisch",
    "Belgium 2016 Olympic souvenir sheet MNH",
    "Belgium 2016 Olympic Block 206 sheet of 5 MNH",
    "Schweiz Bl 22 Olympia sheet of 5 **",
    "Germany 2006 Football set mint",
    "Hungary 1966 Football set unmounted mint",
])
def test_accepted(title):
    assert why(title) is None


@pytest.mark.parametrize("title, reason", [
    ("Ungarn Fußball Satz **", None),
    ("Ungarn Fußball Satz gestempelt", "used / hinged / cover"),
    ("Ungarn Fußball Satz * mit Falz", "used / hinged / cover"),
    ("Ungarn Fußball Satz * Falzrest", "used / hinged / cover"),
    ("Ungarn Fußball Satz MH", "used / hinged / cover"),
    ("Hungary Football set lightly mounted mint", "used / hinged / cover"),
    ("Hungary Football set mint hinged", "used / hinged / cover"),
    ("Ungarn Fußball Satz FDC **", "used / hinged / cover"),
    ("Ungarn Fußball Satz", "no mint word"),
    ("Ungarn Fußball Satz MLH", "used / hinged / cover"),
    ("Fußball Sammlung 200 Marken **", "lot / collection"),
    ("Fußball Lot Europa Sätze **", "lot / collection"),
    ("Olympia Konvolut Sätze **", "lot / collection"),
    ("Olympia Steckkarte Sätze **", "lot / collection"),
    ("Olympia Album Sätze **", "lot / collection"),
    ("Olympia Restposten Sätze **", "lot / collection"),
    ("Ungarn Fußball Satz Kleinbogen **", "sheet"),
    ("Ungarn Fußball Satz Kleinbogensatz **", "sheet"),
    ("Belgium 2018 Football set MNH Sheet of 5", "sheet"),
    ("Belgium 2024 Olympic set minisheet MNH", "sheet"),
    ("Olympia Bogenschießen Satz **", None),
    ("Ungarn Fußball Einzelmarke **", "not a set"),
    ("Ungarn Mi. 1234 Fußball **", "not a set"),
    ("Ungarn Fußball 1v **", "not a set"),
    ("Nordkorea Fußball Satz **", "excluded country"),
    ("North Korea Olympic set MNH", "excluded country"),
    ("Djibouti Football set MNH", "excluded country"),
    ("Guinea-Bissau Fußball Block **", "excluded country"),
    ("Äquatorialguinea Olympia Satz **", "excluded country"),
    ("St. Vincent Grenadines Soccer set MNH", "excluded country"),
])
def test_rules(title, reason):
    assert why(title) == reason


def test_price_and_currency():
    assert why("Ungarn Fußball Satz **", 5.0) is None
    assert why("Ungarn Fußball Satz **", 5.01) == "too expensive"
    assert why("Ungarn Fußball Satz **", None) == "no EUR price"


def test_country_check_only_where_switched_on_and_whole_words():
    assert why("Nordkorea Fußball Satz **", countries=False) is None
    assert why("Somalia Fußball Satz **") is None            # "Mali" is not in "Somalia"
    assert why("Nigeria Fußball Satz **") is None            # "Niger" only as a whole word
    assert why("Lothringen Olympia Satz **") is None         # "Lot" only as a whole word


def test_is_set_needs_two_or_more_or_a_range():
    assert is_set("12 v", RULES) and is_set("3w", RULES) and not is_set("1 W", RULES)
    assert is_set("Mi 100-104", RULES) and is_set("Block 5", RULES) and not is_set("Mi 100", RULES)
    assert not is_set("Viererblock", RULES)


def test_theme_from_category_or_title_olympics_first():
    assert pick_theme("Ungarn Satz **", {"Football"}, RULES) == "Football"
    assert pick_theme("Ungarn Satz **", {"Football", "Olympics"}, RULES) == "Olympics"
    assert pick_theme("Olympia Fußballturnier Satz **", set(), RULES) == "Olympics"
    assert pick_theme("UEFA Euro 2008 Satz **", set(), RULES) == "Football"
    assert pick_theme("Ski-WM Satz **", set(), RULES) == "Football"          # "WM" as asked
    assert pick_theme("Radsport Satz **", set(), RULES) is None
    assert pick_theme("Gemälde Satz **", set(), RULES) is None


def test_prefix_words():
    r = word_re(["Sammlung*", "Lot"])
    assert r.search("Sammlungen") and r.search("Lot") and not r.search("Lotus")
    assert word_re(["*"]).search("Satz **")


def item(i, title, price, cats=("Football",)):
    return (f"v1|{i}|0", ({"itemId": f"v1|{i}|0", "title": title, "buyingOptions": ["FIXED_PRICE"],
                           "price": {"value": str(price), "currency": "EUR"}}, set(cats)))


def test_motifs_cheapest_50_per_theme_olympics_first():
    found = dict([item(i, f"Ungarn Satz ** {i}", 1 + i / 100) for i in range(60)] +
                 [item(100 + i, f"Polen Satz ** {i}", 4 - i / 100, ("Olympics",)) for i in range(55)])
    out = theme_matches(JOBS["motifs"], CFG, found)
    assert [m["theme"] for m in out] == ["Olympics"] * 50 + ["Football"] * 50
    oly = [m["price"] for m in out[:50]]
    assert oly == sorted(oly) and max(oly) == pytest.approx(3.95)        # 3.96-4.00 are left out
    assert out[50]["price"] == 1.0 and out[-1]["price"] == pytest.approx(1.49)


def test_total_limit_cheapest_100_and_without_category_a_theme_word_is_needed():
    found = dict([item(i, f"Ungarn Fußball Satz ** {i}", 1 + i / 100, (None,)) for i in range(70)] +
                 [item(100 + i, f"Polen Olympia Satz ** {i}", 2 + i / 100, (None,)) for i in range(70)] +
                 [item(300, "Polen Radsport Satz **", 0.5, (None,))])
    out = theme_matches(dict(JOBS["motifs"], limit={"total": 100}, exclude_countries=False), CFG, found)
    assert len(out) == 100 and "Radsport" not in " ".join(m["title"] for m in out)
    prices = [m["price"] for m in out]
    assert prices == sorted(prices) and prices[-1] < 2.31
