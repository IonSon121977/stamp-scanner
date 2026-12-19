"""catalogue.py -- the owner's want lists per country (data/catalogue/<country>.csv). READ ONLY:
the scanner never writes these files; only the owner edits them.

Columns (";"-separated, edit on GitHub):
  michel        "2234-2241", "2234A-2241A", "Block 54"
  title         Football / Olympic Games / ... (shown in the e-mail)
  price         not used by the scanner (kept for the owner)
  michel_price  catalogue value (** column)
  max_price     the owner's max price
  wanted        "yes" = search for this set
Max price: max_price, else the Michel price under 2 EUR, else 25 % -- never under 1 EUR
(wantlist.max_price). The country of a listing is the FIRST country named in its title.
"""

import csv
from pathlib import Path

from .core import DATA_DIR, DOCS_DATA_DIR, ROOT, load_json, save_json
from .matching import word_re
from .wantlist import Entry, max_price, parse_michel

CATALOGUE_DIR = DATA_DIR / "catalogue"
SUMMARY_F = DOCS_DATA_DIR / "catalogue.json"     # for the dashboard
COUNTRIES_F = ROOT / "config" / "countries.json"
YES = {"yes", "ja", "y", "x", "1", "true"}


# -- countries ----------------------------------------------------------------------------------
def load_countries(path=None) -> dict:
    return load_json(path or COUNTRIES_F, {}).get("countries", {})


def compile_countries(countries: dict) -> dict:
    return {key: word_re(c["words"]) for key, c in countries.items()}


def country_of(title: str, compiled: dict):
    """The country named first in the title (longest name wins at the same place), or None."""
    best = None
    for key, rx in compiled.items():
        m = rx.search(title)
        if m:
            cand = (m.start(), -(m.end() - m.start()), key)
            if best is None or cand < best:
                best = cand
    return best[2] if best else None


# -- reading the lists --------------------------------------------------------------------------
def _num(text):
    text = str(text or "").strip().replace(",", ".").replace("€", "").strip()
    try:
        return float(text) if text else None
    except ValueError:
        return None


def load_list(path) -> dict:
    """michel -> row (dict of the CSV columns, prices as float or None)."""
    path = Path(path)
    if not path.exists():
        return {}
    rows = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            if not (r.get("michel") or "").strip():
                continue
            rows[r["michel"].strip()] = {
                "michel": r["michel"].strip(), "title": (r.get("title") or "").strip(),
                "price": _num(r.get("price")), "michel_price": _num(r.get("michel_price")),
                "max_price": _num(r.get("max_price")), "wanted": (r.get("wanted") or "").strip()}
    return rows


def wanted_entries(directory=None, countries=None) -> tuple:
    """-> ({country: [Entry]}, problems). A wanted row needs max_price or a Michel price."""
    directory = Path(directory or CATALOGUE_DIR)
    countries = countries if countries is not None else load_countries()
    out, problems = {}, []
    for path in sorted(directory.glob("*.csv")):
        key = path.stem
        for row in load_list(path).values():
            if row["wanted"].lower() not in YES:
                continue
            p = parse_michel(row["michel"])
            top, source = max_price(row["michel_price"], row["max_price"])
            if p is None or top is None or key not in countries:
                problems.append(f"{key}.csv {row['michel']}: " + (
                    "unknown country file" if key not in countries else
                    "Michel number not readable" if p is None else "no max_price and no michel_price"))
                continue
            out.setdefault(key, []).append(Entry(
                countries[key]["label"], row["michel"], p["start"], p["end"], p["kind"], p["variant"],
                p["extra"], row["title"], row["michel_price"], top, source))
    return out, problems


def save_summary(updated: str, path=None) -> None:
    """Counts per country for the dashboard (docs/data/catalogue.json) -- not the lists themselves."""
    save_json(path or SUMMARY_F, {"updated": updated, "countries": summary()})


def summary(directory=None, countries=None) -> list:
    directory = Path(directory or CATALOGUE_DIR)
    countries = countries if countries is not None else load_countries()
    out = []
    for path in sorted(directory.glob("*.csv")):
        rows = load_list(path).values()
        out.append({"country": countries.get(path.stem, {}).get("label", path.stem), "file": path.name,
                    "sets": len(rows), "wanted": sum(r["wanted"].lower() in YES for r in rows)})
    return out
