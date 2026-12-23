import pytest

from conftest import FIXTURES, ROOT
from sslib.wantlist import entries_from_rows, import_excel, load_csv, max_price, parse_michel, write_csv

SAMPLE = FIXTURES / "romania_sample.xls"


@pytest.mark.parametrize("cell, start, end, kind, variant, extra", [
    ("303-307", 303, 307, "", "", ""),
    (884.0, 884, 884, "", "", ""),
    ("372-374X", 372, 374, "", "X", ""),
    ("1738A-1749A Zf", 1738, 1749, "", "A", "Zf"),
    ("1161x", 1161, 1161, "", "x", ""),
    ("1225A", 1225, 1225, "", "A", ""),
    ("A817-A820", 817, 820, "", "", ""),
    ("Block 1", 1, 1, "Block", "", ""),
    ("BL3", 3, 3, "Block", "", ""),
    ("BL 15", 15, 15, "Block", "", ""),
    ("Bl 42", 42, 42, "Block", "", ""),
    ("BL7 ", 7, 7, "Block", "", ""),
])
def test_parse_michel(cell, start, end, kind, variant, extra):
    assert parse_michel(cell) == {"start": start, "end": end, "kind": kind, "variant": variant, "extra": extra}


@pytest.mark.parametrize("cell", ["", "doar Romf", "307-303", "372X-374Y", "tot fara 1603"])
def test_parse_michel_rejects(cell):
    assert parse_michel(cell) is None


@pytest.mark.parametrize("michel, given, expected", [
    (26.0, 6.0, (6.0, "list")),          # column filled in -> used as is
    (1.0, None, (1.0, "michel<2")),       # Michel under 2 EUR -> Michel price
    (1.99, None, (1.99, "michel<2")),
    (2.0, None, (1.0, "25%, min 1€")),    # exactly 2 EUR is not "under 2"; 0.50 -> 1 EUR floor
    (4.0, None, (1.0, "25%")),            # 25 % = exactly 1 EUR
    (3.6, None, (1.0, "25%, min 1€")),
    (0.5, None, (1.0, "michel<2, min 1€")),
    (5.0, 0.8, (1.0, "list, min 1€")),    # the owner's own max under 1 EUR too
    (70.0, None, (17.5, "25%")),
    (None, None, (None, "")),
])
def test_max_price_rule(michel, given, expected):
    assert max_price(michel, given) == expected


def test_import_sample_counts_and_rows():
    entries, skipped = import_excel(SAMPLE, "Romania")
    assert len(entries) == 94 and len(skipped) == 12
    assert {e.max_source for e in entries} == {"list", "michel<2", "25%", "25%, min 1€"}
    assert min(e.max_eur for e in entries) == 1.0                    # 1 EUR floor everywhere
    by = {(e.michel, e.kind): e for e in entries}
    assert by[("303-307", "")].max_eur == 6.0
    assert by[("817-820", "")].start == 817                       # A817-A820 stored as 817-820
    assert by[("867-873", "Kleinbogen")].max_eur == 11.0          # Kleinbogen from the description
    assert by[("867-873", "")].max_eur == 6.0
    assert by[("1040", "")].max_eur == 1.0 and by[("1040", "")].max_source == "michel<2"
    assert by[("1225A", "")].max_eur == 1.0 and by[("1225A", "")].max_source == "25%, min 1€"   # 25 % of 2.00
    assert by[("1647-1654 Zf", "")].max_eur == 17.5 and by[("1647-1654 Zf", "")].extra == "Zf"
    assert by[("Block 1", "Block")].start == 1
    assert all(e.country == "Romania" for e in entries)
    reasons = {text for _, _, _, text in skipped}
    assert any("doar Romf" in t for t in reasons) and any("tot fara" in t for t in reasons)


def test_header_found_below_other_rows_and_empty_rows_ignored():
    rows = [["My stamps"], [], ["MichelCatNo", "Description", "Michel Price", "Max Price to buy"],
            ["", "", "", ""], ["418", "Efigia", 20.0, ""], ["", "no number", 5.0, 1.0]]
    entries, skipped = entries_from_rows(rows, "Romania")
    assert [(e.michel, e.max_eur) for e in entries] == [("418", 5.0)]
    assert skipped == [(6, "no Michel number", "no number")]


def test_csv_round_trip(tmp_path):
    entries, _ = import_excel(SAMPLE, "Romania")
    write_csv(entries, tmp_path / "r.csv")
    assert load_csv(tmp_path / "r.csv") == entries


def test_committed_romania_csv_can_be_read():
    """The owner may change prices and rows: only what the scanner needs is checked."""
    entries = load_csv(ROOT / "data" / "wantlist" / "romania.csv")
    assert entries
    for e in entries:
        assert e.country == "Romania" and e.max_eur > 0, e.michel
        p = parse_michel(e.michel)
        assert p and (p["start"], p["end"], p["variant"]) == (e.start, e.end, e.variant), f"{e.michel}: from / to / variant"
