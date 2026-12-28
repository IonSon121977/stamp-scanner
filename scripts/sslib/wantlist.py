"""wantlist.py -- the owner's missing sets: Excel import, max-price rule, CSV file per country.

Max price for a row (the price a listing must not exceed):
  1. the "Max Price to buy" column, when filled in
  2. else the Michel price, when it is under 2 EUR
  3. else 25 % of the Michel price
  -- and never under 1 EUR (MIN_MAX)
Rows without a Michel number (or without any price) are skipped and reported.
Optional columns of the CSV (not in the Excel): nominal_ron = face value of a new set, shown instead of the Michel price;
check = what is unsure about the row, shown in the e-mail; year = year of issue: a title with only other years is another stamp.
"""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

CHEAP_LIMIT = 2.0          # Michel price under this -> the Michel price is the max price
SHARE = 0.25               # otherwise 25 % of the Michel price
MIN_MAX = 1.0              # a max price under this becomes this
COLUMNS = ["country", "michel", "from", "to", "kind", "variant", "extra", "description",
           "michel_eur", "max_eur", "max_source", "nominal_ron", "check", "year"]

PAIR = "I+II"              # "Block 624 I+II": both types of a block together
_BLOCK = re.compile(r"^(?:block|bloc|bl)\s*\.?\s*(\d+)(\s+I\+II)?$", re.I)
# "303-307", "372-374X", "1738A-1749A Zf", "1161x", "A817-A820" (A prefix dropped: 817-820)
_NUM = re.compile(r"^A?(\d+)([a-z]?)(?:\s*-\s*A?(\d+)([a-z]?))?(?:\s+(zf))?$", re.I)


@dataclass(frozen=True)
class Entry:
    country: str
    michel: str            # as written in the owner's list
    start: int
    end: int
    kind: str              # "", "Block" or "Kleinbogen"
    variant: str           # "", "X", "Y", "A", "B", "x", ...
    extra: str             # "", "Zf" or "I+II" (PAIR)
    description: str
    michel_eur: object     # float or None
    max_eur: float
    max_source: str        # "list", "michel<2" or "25%"
    nominal_ron: object = None      # face value in RON (sets since 2011) or None
    check: str = ""        # what is unsure about the row
    year: object = None    # year of issue or None


def _num(value):
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip().replace(",", ".")
    try:
        return float(text) if text else None
    except ValueError:
        return None


def _cell_text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return " ".join(str(value or "").split())


def parse_michel(value):
    """Michel cell -> dict(start, end, kind, variant, extra), or None if it is not a number."""
    text = _cell_text(value)
    m = _BLOCK.match(text)
    if m:
        n = int(m.group(1))
        return {"start": n, "end": n, "kind": "Block", "variant": "", "extra": PAIR if m.group(2) else ""}
    m = _NUM.match(text)
    if not m:
        return None
    a, va, b, vb, zf = m.groups()
    if va and vb and va.lower() != vb.lower():
        return None
    start, end = int(a), int(b or a)
    if end < start:
        return None
    return {"start": start, "end": end, "kind": "", "variant": va or vb or "",
            "extra": "Zf" if zf else ""}


def max_price(michel_eur, given):
    """-> (max price, source) following the rule in the module text; (None, "") if no price."""
    if given is not None:
        top, source = round(given, 2), "list"
    elif michel_eur is None:
        return None, ""
    elif michel_eur < CHEAP_LIMIT:
        top, source = round(michel_eur, 2), "michel<2"
    else:
        top, source = round(michel_eur * SHARE, 2), "25%"
    if top < MIN_MAX:
        return MIN_MAX, source + ", min 1€"
    return top, source


def _header_columns(row):
    cols = {}
    for i, cell in enumerate(row):
        h = str(cell or "").strip().lower()
        if "max" in h:
            cols["max"] = i
        elif "michel" in h and ("price" in h or "pret" in h):
            cols["price"] = i
        elif h.startswith("michel"):
            cols["michel"] = i
        elif h.startswith("desc"):
            cols["desc"] = i
    return cols if {"michel", "desc", "price", "max"} <= cols.keys() else None


def entries_from_rows(rows: list, country: str) -> tuple:
    """Rows of one sheet (lists of cell values) -> (entries, skipped). Rows above the header
    and empty rows are ignored; skipped = [(row number, reason, text)]."""
    entries, skipped, cols = [], [], None
    for n, row in enumerate(rows, start=1):
        if cols is None:
            cols = _header_columns(row)
            continue
        cell = lambda key: row[cols[key]] if cols[key] < len(row) else ""   # noqa: E731
        if not any(_cell_text(c) for c in row):
            continue
        desc = _cell_text(cell("desc"))
        parsed = parse_michel(cell("michel"))
        if parsed is None:
            skipped.append((n, "no Michel number", f"{_cell_text(cell('michel'))} {desc}".strip()))
            continue
        michel_eur = _num(cell("price"))
        top, source = max_price(michel_eur, _num(cell("max")))
        if top is None:
            skipped.append((n, "no price", f"{_cell_text(cell('michel'))} {desc}"))
            continue
        kind = parsed["kind"] or ("Kleinbogen" if "kleinbogen" in desc.lower() else "")
        michel = re.sub(r"(?:^|(?<=-))A(?=\d)", "", _cell_text(cell("michel")))   # A817-A820 -> 817-820
        entries.append(Entry(country, michel, parsed["start"], parsed["end"],
                             kind, parsed["variant"], parsed["extra"], desc, michel_eur, top, source))
    return entries, skipped


def read_sheets(path) -> list:
    """Every sheet of an .xls / .xlsx file as (name, rows)."""
    path = Path(path)
    if path.suffix.lower() == ".xls":
        import xlrd
        book = xlrd.open_workbook(str(path))
        return [(s.name, [s.row_values(r) for r in range(s.nrows)]) for s in book.sheets()]
    import openpyxl
    book = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    return [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in book.worksheets]


def import_excel(path, country: str) -> tuple:
    """All sheets with a header row -> (entries, skipped [(sheet, row, reason, text)])."""
    entries, skipped = [], []
    for name, rows in read_sheets(path):
        e, s = entries_from_rows(rows, country)
        entries += e
        skipped += [(name,) + x for x in s]
    return entries, skipped


def _fmt(v) -> str:
    return "" if v is None else f"{v:.2f}"


def write_csv(entries: list, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(COLUMNS)
        for e in entries:
            w.writerow([e.country, e.michel, e.start, e.end, e.kind, e.variant, e.extra,
                        e.description, _fmt(e.michel_eur), _fmt(e.max_eur), e.max_source,
                        _fmt(e.nominal_ron), e.check, e.year or ""])


def load_csv(path) -> list:
    out = []
    with Path(path).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            out.append(Entry(r["country"], r["michel"], int(r["from"]), int(r["to"]), r["kind"],
                             r["variant"], r["extra"], r["description"], _num(r["michel_eur"]),
                             float(r["max_eur"]), r["max_source"], _num(r.get("nominal_ron")), r.get("check") or "",
                             int(_num(r.get("year")) or 0) or None))
    return out

