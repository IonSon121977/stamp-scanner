"""newer.py -- sets issued after the last year the owner's want list covers (job "newer").

config/countries.json "after_year": 2015 = the owner knows what is missing up to 2015; from 2016 on
there is no list of missing sets. So everything newer is sent, except what the owner already has
(data/owned/<country>.csv, column "michel"; READ ONLY, only the owner edits it).

A listing is kept when ALL of these hold:
  - it is newer: the first year in the title is after "after_year" (and not in the future); with no
    year in the title, a Michel number above "after_michel" (optional) counts instead
  - it is a mint set, not a lot, in EUR, at or under the job's max price (rules of theme.py)
  - its Michel numbers are not all in the owned list (same variant letter; Block only with Block)
Listings without a Michel number cannot be compared with the owned list: own section, "please check".
"""

import csv
import re
from pathlib import Path

from .core import DATA_DIR, now_utc
from .matching import find_refs
from .theme import compile_rules, reject_reason
from .wantlist import parse_michel

OWNED_DIR = DATA_DIR / "owned"
_YEAR = re.compile(r"(?<![\d.,])((?:18|19|20)\d{2})(?![\d])")


def read_title(title: str, this_year: int) -> tuple:
    """-> (first year in the title or None, Michel references). A Michel number is never read as a
    year; only in "Mi. 4600-4603, 2016" the last number is a year (far below the first number)."""
    refs, first, years, rest = [], {}, [], title
    for r in find_refs(title):
        start = first.setdefault((r.text, r.block), r.start)
        if not r.block and r.start == r.end and 1840 <= r.start <= this_year < start:
            years.append(r.start)
            continue
        refs.append(r)
    for r in refs:
        rest = rest.replace(r.text, " ")
    years = [int(y) for y in _YEAR.findall(rest)] or years
    return (years[0] if years else None), refs


def load_owned(country: str, directory=None) -> tuple:
    """-> ([parsed Michel numbers], problems)."""
    path = Path(directory or OWNED_DIR) / f"{country}.csv"
    owned, problems = [], []
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                text = (row.get("michel") or "").strip()
                if not text:
                    continue
                p = parse_michel(text)
                if p:
                    owned.append(p)
                else:
                    problems.append(f"owned/{path.name} {text}: Michel number not readable")
    return owned, problems


def is_owned(refs: list, owned: list) -> bool:
    """True when every Michel / Block number of the listing is in the owned list."""
    have = {(p["kind"] == "Block", p["variant"].lower(), n) for p in owned
            for n in range(p["start"], p["end"] + 1)}
    return bool(refs) and all((r.block, r.variant, n) in have for r in refs for n in range(r.start, r.end + 1))


def is_newer(year, refs: list, country: dict, this_year: int) -> bool:
    if year is not None:
        return country["after_year"] < year <= this_year
    last = country.get("after_michel")
    return bool(last) and any(not r.block and r.start > last for r in refs)


def ref_name(r) -> str:
    """As the owner writes it in the owned list: "4600-4603", "4610A", "Block 250"."""
    v = r.variant.upper()
    return ("Block " if r.block else "") + f"{r.start}{v}" + (f"-{r.end}{v}" if r.end > r.start else "")


def newer_job(job: dict, countries: dict, seen: list) -> tuple:
    """-> (job with one search per country with "after_year", {country: owned}, problems, state keys).
    A country (or year) not in `seen` was never searched: its search has no "new since" limit."""
    from .scanner import country_search
    searches, owned, problems, keys = [], {}, [], []
    for key in sorted(k for k, c in countries.items() if c.get("after_year")):
        if not countries[key].get("category_id"):
            problems.append(f"{countries[key]['label']}: after_year is set, but no eBay category_id in "
                            f"config/countries.json - not searched")
            continue
        state_key = f"{key}:{countries[key]['after_year']}"
        searches.append(dict(country_search(key, countries[key], job["query"]), first=state_key not in seen))
        keys.append(state_key)
        owned[key], bad = load_owned(key)
        problems += bad
    return dict(job, searches=searches), owned, problems, keys


def newer_matches(job: dict, cfg: dict, found: dict, owned: dict, countries: dict, this_year=None) -> list:
    """Per country: listings with a Michel number, then those to check by hand; cheapest first."""
    from .scanner import item_price, listing_row
    this_year, rules, keep = this_year or now_utc().year, compile_rules(cfg), []
    for item, tags in found.values():
        title, price = item.get("title", ""), item_price(item)
        year, refs = read_title(title, this_year)
        for key in sorted(t for t in tags if t in owned):
            c = countries[key]
            if (not is_newer(year, refs, c, this_year) or is_owned(refs, owned[key])
                    or reject_reason(title, price, job["max_eur"], rules, False)):
                continue
            names = ", ".join(dict.fromkeys(ref_name(r) for r in refs))
            hit = (f"{year or 'no year in the title'} · Michel {names} · have it? add it to data/owned/{key}.csv"
                   if refs else f"{year} · no Michel number in the title: not compared with your owned list")
            section = c["label"] + ("" if refs else ": no Michel number, please check")
            keep.append(((c["label"], not refs, price, title), listing_row(item, price, [hit], section)))
            break
    return [row for _, row in sorted(keep, key=lambda k: k[0])]
