"""The owner's country want lists (data/catalogue/<country>.csv): read only, wanted rows, countries."""

import pytest

from sslib.catalogue import load_countries, load_list, summary, wanted_entries

COUNTRIES = load_countries()
HEAD = "michel;title;price;michel_price;max_price;wanted\n"


def test_wanted_rows_become_entries_with_1_euro_floor(tmp_path):
    (tmp_path / "ungarn.csv").write_text(
        HEAD +
        "2234-2241;Football;3.50;12.00;4.00;yes\n"      # own max price
        "2250-2255;Football;;12.00;;yes\n"              # 25 % of Michel = 3.00
        "2256;Football;;2.00;;yes\n"                    # 25 % = 0.50 -> 1.00
        "2260;Sport;;1.50;;x\n"                         # Michel under 2 EUR = 1.50
        "2261;Sport;;0.80;;yes\n"                       # Michel 0.80 -> 1.00
        "2262;Sport;;;0.50;ja\n"                        # own max 0.50 -> 1.00
        "2270-2272;Sport;;;;yes\n"                      # no price at all -> problem
        "Block 54;Olympic Games;;;5;\n", encoding="utf-8")   # not wanted
    (tmp_path / "atlantis.csv").write_text(HEAD + "1;x;;;1;yes\n", encoding="utf-8")
    entries, problems = wanted_entries(tmp_path, COUNTRIES)
    assert [(e.michel, e.max_eur, e.max_source) for e in entries["ungarn"]] == [
        ("2234-2241", 4.0, "list"), ("2250-2255", 3.0, "25%"), ("2256", 1.0, "25%, min 1€"),
        ("2260", 1.5, "michel<2"), ("2261", 1.0, "michel<2, min 1€"), ("2262", 1.0, "list, min 1€")]
    assert entries["ungarn"][0].country == "Hungary"
    assert problems == ["atlantis.csv 1: unknown country file",
                        "ungarn.csv 2270-2272: no max_price and no michel_price"]


def test_year_is_shown_behind_the_title(tmp_path):
    (tmp_path / "belgien.csv").write_text("michel;year;title;price;michel_price;max_price;wanted\n"
                                          "2814;1998;Football;;2.00;;yes\n", encoding="utf-8")
    assert [e.description for e in wanted_entries(tmp_path, COUNTRIES)[0]["belgien"]] == ["Football 1998"]


def test_reads_comma_prices_euro_signs_and_skips_empty_rows(tmp_path):
    (tmp_path / "ungarn.csv").write_text(HEAD + "100-104;Sport;1,50;;4,5 €;Ja\n;;;;;\n", encoding="utf-8")
    rows = load_list(tmp_path / "ungarn.csv")
    assert list(rows) == ["100-104"] and rows["100-104"]["max_price"] == 4.5 and rows["100-104"]["price"] == 1.5


def test_summary(tmp_path):
    (tmp_path / "ungarn.csv").write_text(HEAD + "1-2;Sport;;;;yes\n3-4;Sport;;;;\n", encoding="utf-8")
    assert summary(tmp_path, COUNTRIES) == [{"country": "Hungary", "file": "ungarn.csv", "sets": 2, "wanted": 1}]


def test_countries_file_covers_europe():
    for key in ("ungarn", "oesterreich", "tuerkei", "zypern", "sowjetunion", "jugoslawien", "ddr", "saarland",
                "tschechoslowakei", "rumaenien", "belgien", "bosnien"):
        assert COUNTRIES[key]["label"] and "category_id" in COUNTRIES[key]


def test_catalogue_module_has_no_writer_for_the_lists():
    from sslib import catalogue
    for name in ("record", "save_list"):
        assert not hasattr(catalogue, name)
