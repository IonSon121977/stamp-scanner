"""olympic.py -- Olympic sets the owner does not have (job "olympic").

Lists (READ ONLY, only the owner edits them):
  data/olympic/europe.csv             the sets to look for ("wanted" = yes)
  data/collection/my_collection.csv   what the owner has: left out in every run
Search: Olympic words + mint words in all stamps of ebay.at (Germany, Austria and Switzerland are not
inside eBay's category Europe). A listing is kept when ALL of these hold:
  - the country is clear: named in the title, else in the names of the listing's eBay categories
    (config/olympic_countries.json); a title naming a country outside the list is left out
  - mint, not used / hinged, not a lot, not a sheet (words of the theme jobs)
  - a Michel or Block number in the title is exactly one set of the list, in the same version:
    no letter in the title = the perforated set; "B" or "ungezähnt" = the imperforate one
  - the years in the title, if any, fit the year of issue (the Games can be up to 4 years later)
  - the price is in EUR and at or under the max price
Max price of a row: max_price, else 80 % of nominal_eur, else 80 % of a freestampcatalogue.com price (config
"shop_shares"), else the Michel rule (wantlist.max_price; kosel.com prices too); never under 1 EUR. A row with none of these prices is sent with the Michel price it needs.
"""

import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .catalogue import YES, _num
from .core import DATA_DIR, ROOT, load_json, log, now_utc
from .matching import find_refs, word_re
from .newer import _YEAR, read_title
from .wantlist import MIN_MAX, SHARE, max_price

LIST_F = DATA_DIR / "olympic" / "europe.csv"
COLLECTION_F = DATA_DIR / "collection" / "my_collection.csv"
NAMES_F = ROOT / "config" / "olympic_countries.json"
YEARS_BEFORE, YEARS_AFTER = 1, 4          # medal winners: Games the year before; host cities: 4 years after
PRICED, UNPRICED = "Price known: at or under your max", "No price in the list: check the Michel price"
_PART = re.compile(r"(Block )?(\d+)([A-Z]?)(?:-(\d+)([A-Z]?))?")
_LETTER_APART = re.compile(r"\s+([C-G]|I{1,3}|IV)(?!\w)")          # "1687-1691 D", "Block 198 I"; A, B, X, Y: matching.py
_IMPERF = word_re(["ungezähnt*", "ungez.", "ungez", "geschnitten*", "geschn.", "imperf*", "unperforated", "non dentelé*"])


@dataclass(frozen=True)
class OlympicSet:
    country: str
    year: int
    michel: str
    block: bool
    ranges: tuple          # ((start, end), ...)
    variant: str           # lower case, "" if none
    imperf: bool
    title: str
    source: str            # "nominal", "price", "max" or "" (no price)
    value: object          # the nominal value or Michel / shop price, or None
    price_from: str        # "" = Michel, else the shop
    max_eur: object        # None when there is no price


# -- the lists ----------------------------------------------------------------------------------
def parse_number(text: str):
    """"1686A-1696A", "Block 30B", "399, 401" -> (block, ranges, variant), or None."""
    ranges, variants, blocks = [], set(), set()
    for part in text.split(","):
        m = _PART.fullmatch(part.strip())
        if not m or (m[3] and m[5] and m[3] != m[5]):
            return None
        a, b = int(m[2]), int(m[4] or m[2])
        if b < a:
            return None
        ranges.append((a, b))
        variants.add((m[3] or m[5]).lower() if m[4] else m[3].lower())
        blocks.add(bool(m[1]))
    if len(variants) > 1 or len(blocks) > 1:
        return None
    return blocks.pop(), tuple(ranges), variants.pop()


def _numbers(ranges) -> set:
    return {n for a, b in ranges for n in range(a, b + 1)}


def load_collection(path=None) -> dict:
    """What the owner has: {(country, block, imperforate): {numbers}}. Rows without a number are ignored."""
    have = {}
    with Path(path or COLLECTION_F).open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            p = parse_number(re.sub(r"\s+Zf$", "", (r["michel"] or "").strip()))
            if p:
                key = (r["country"], p[0], r["perforation"] == "imperforate")
                have.setdefault(key, set()).update(_numbers(p[1]))
    return have


def load_sets(nominal_share: float, path=None, collection=None, shop_shares=None) -> tuple:
    """-> ([OlympicSet] still missing, Counter of the rows left out, state key of the list). The key changes
    when a row is added, wanted again or gets another max price -- not when a set is added to the collection."""
    have, sets, left, rows = load_collection(collection), [], Counter(), []
    with Path(path or LIST_F).open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            r = {k: (v or "").strip() for k, v in r.items() if k}
            if r["wanted"].lower() not in YES:
                left["not wanted"] += 1
                continue
            p = parse_number(r["michel"])
            if p is None:
                left["number cannot be searched"] += 1
                continue
            block, ranges, variant = p
            imperf = r["imperforate"].lower() in YES
            given, nominal, michel = (_num(r[k]) for k in ("max_price", "nominal_eur", "michel_price"))
            source, value = ("max", michel or nominal) if given is not None else \
                ("nominal", nominal) if nominal is not None else ("price", michel) if michel is not None else ("", None)
            share = nominal_share if source == "nominal" else (shop_shares or {}).get(r["price_from"].lower())
            top = max_price(michel, value * share if share and source in ("nominal", "price") else given)[0]
            rows.append([r["country"], r["michel"], imperf, top])
            if _numbers(ranges) <= have.get((r["country"], block, imperf), set()):
                left["owned"] += 1
                continue
            sets.append(OlympicSet(r["country"], int(r["year"]), r["michel"], block, ranges, variant, imperf,
                                   r["title"], source, value, r["price_from"], top))
    return sets, left, "list:" + hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12]


# -- the country of a listing -------------------------------------------------------------------
@lru_cache(maxsize=None)
def _patterns(path):
    data = load_json(path, {})
    names = {}
    for country, words in data["names"].items():
        for w in words:
            names.setdefault(w, set()).add(country)
    start = {w: c for w, c in names.items() if w.startswith("^")}
    return ([(word_re([w]), c) for w, c in names.items() if w not in start]
            + [(re.compile(r"\s*" + word_re([w[1:]]).pattern, re.I), c) for w, c in start.items()],
            len(start), data["narrower"], word_re(data["other"]))


def countries_in(text: str) -> list:
    """[{countries}] named in the text, in order; a longer name wins over one inside it."""
    patterns, n_start, _, _ = _patterns(NAMES_F)
    spans = []
    for i, (rx, c) in enumerate(patterns):
        ms = [m for m in [rx.match(text)] if m] if i >= len(patterns) - n_start else rx.finditer(text)
        spans += [(m.start(), m.end(), c) for m in ms]
    keep = [s for s in spans if not any(o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)]
    return [c for _, _, c in sorted(keep, key=lambda s: s[0])]


def country_of(title: str, category_names: list, excluded) -> set:
    """Possible countries of a listing (more than one for "Russland": Russia or USSR); empty = not clear."""
    _, _, narrower, other = _patterns(NAMES_F)
    if excluded.search(title) or other.search(title):
        return set()
    named = countries_in(title)
    by_category = {c for name in category_names for found in countries_in(name) for c in found}
    pool = by_category
    if named:
        pool = set(named[0])
        for c in named[0]:                                       # "Deutschland ... DDR" -> DDR
            pool |= {n for s in named for n in s if n in narrower.get(c, [])}
        everything = set().union(*named)
        if by_category & everything and len(named) > 1:
            pool = by_category & everything
    return {c for c in pool if not (set(narrower.get(c, [])) & pool)}


# -- matching -----------------------------------------------------------------------------------
def version_ok(s: OlympicSet, letter: str, imperf_word: bool) -> bool:
    if letter and letter == s.variant:
        return not (letter == "a" and imperf_word)
    if letter:                                                   # the list has no letter, the title has one
        return not s.variant and letter == ("b" if s.imperf else "a") and (s.imperf or not imperf_word)
    return imperf_word if s.imperf else not imperf_word and s.variant in ("", "a")


def find_sets(refs: list, imperf_word: bool, years: list, sets: list) -> list:
    """-> [(set, matched title text)]."""
    hits = []
    for s in sets:
        if years and not any(s.year - YEARS_BEFORE <= y <= s.year + YEARS_AFTER for y in years):
            continue
        mine = [r for r in refs if r.block == s.block and version_ok(s, r.variant, imperf_word)]
        if len(s.ranges) == 1:
            found = [r for r in mine if (r.start, r.end) == s.ranges[0]]
        else:                                                    # "399, 401": all parts, nothing else
            found = mine if _numbers((r.start, r.end) for r in mine) == _numbers(s.ranges) else []
        if found:
            hits.append((s, found[0].text))
    return hits


def read_listing(title: str, this_year: int) -> tuple:
    """-> (years in the title, Michel references with their version letter)."""
    first, refs = read_title(title, this_year)
    rest = title
    for r in refs:
        rest = rest.replace(r.text, " ")
    years = [int(y) for y in _YEAR.findall(rest)] or ([first] if first else [])
    for i, r in enumerate(refs):
        m = _LETTER_APART.match(title, title.find(r.text) + len(r.text))
        if m and not r.variant:
            refs[i] = replace(r, variant=m[1].lower())
    return years, refs


def needed_michel(price: float) -> str:
    if price <= MIN_MAX:
        return f"at or under your {MIN_MAX:.0f} € minimum: always fine"
    return f"good if Michel is {price / SHARE:.2f} € or more"


def hit_text(s: OlympicSet, price: float, text: str) -> str:
    name = f"{s.country} {s.year} · {s.michel}{' imperforate' if s.imperf else ''} · {s.title}"
    if s.max_eur is None:
        return f"{name} · {needed_michel(price)} · title: “{text}”"
    kind = "nominal" if s.source == "nominal" else f"{s.price_from} price" if s.price_from else "Michel"
    value = f"{kind} {s.value:.2f} € · " if s.value is not None else ""
    return f"{name} · {value}max {s.max_eur:.2f} € · title: “{text}”"


def olympic_job(job: dict, seen: list) -> tuple:
    """-> (job with its searches, sets, state keys). When the list was changed since the last run, all
    listings online are searched again (those already e-mailed stay out); else only new ones."""
    sets, left, key = load_sets(job["nominal_share"], shop_shares=job["shop_shares"])
    log.info(f"  [{job['name']}] {len(sets)} sets to look for; left out: "
             + (", ".join(f"{n} {why}" for why, n in left.most_common()) or "none"))
    search = {"category_ids": job["category_ids"], "first": key not in seen,
              "queries": [f"{w} {job['query']}" for w in job["olympic_words"]]}
    return dict(job, searches=[search]), sets, [key]


def olympic_matches(job: dict, cfg: dict, found: dict, sets: list, this_year=None) -> list:
    """Priced sets first, then those without a price; by country, cheapest first."""
    from .scanner import item_price, listing_row
    from .theme import compile_rules, is_sheet
    rules, this_year, keep = compile_rules(cfg), this_year or now_utc().year, []
    by_country, why, unclear = {}, Counter(), Counter()
    for s in sets:
        by_country.setdefault(s.country, []).append(s)
    for item, _ in found.values():
        title, price = item.get("title", ""), item_price(item)
        names = [c.get("categoryName") or "" for c in item.get("categories") or []]
        years, refs = read_listing(title, this_year)
        reason, hits = None, []
        if price is None:
            reason = "no EUR price"
        elif rules.used.search(title) or not rules.mint.search(title):
            reason = "not mint"
        elif rules.lots.search(title) or is_sheet(title, rules):
            reason = "lot / sheet"
        elif not refs:
            reason = "no Michel number"
        else:
            countries = country_of(title, names, rules.countries)
            if not countries:
                reason = "country not clear or not in the list"
                unclear[" > ".join(names[-2:]) or "no category name"] += 1
            else:
                pool = [s for c in countries for s in by_country.get(c, [])]
                hits = find_sets(refs, _IMPERF.search(title) is not None, years, pool)
                reason = None if hits else "not a set of the list"
        if hits:
            priced = [h for h in hits if h[0].max_eur is not None and price <= h[0].max_eur + 1e-9]
            free = [h for h in hits if h[0].max_eur is None] if price <= job["unpriced_max_eur"] + 1e-9 else []
            hits = priced or free
            reason = None if hits else "too expensive"
        why[reason or "match"] += 1
        if reason:
            continue
        section = PRICED if hits[0][0].max_eur is not None else UNPRICED
        row = listing_row(item, price, [hit_text(s, price, text) for s, text in hits], section)
        keep.append(((section != PRICED, hits[0][0].country, price, title), row))
    log.info(f"  [{job['name']}] result: " + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing new"))
    if unclear:
        log.info(f"  [{job['name']}] eBay categories of the unclear ones: "
                 + ", ".join(f"{n} {c}" for c, n in unclear.most_common(8)))
    return [row for _, row in sorted(keep, key=lambda k: k[0])]
