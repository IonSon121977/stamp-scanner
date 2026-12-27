"""setlist.py -- sets of a list the owner does not have (job type "sets": jobs "olympic", "football" and "wwf").

Lists (READ ONLY, only the owner edits them):
  job "list"                          the sets to look for ("wanted" = yes): data/olympic/europe.csv, data/football/world.csv, data/wwf/wwf.csv
  data/collection/my_collection.csv   what the owner has: left out in every run
Search: the words of the job + mint words in all stamps of ebay.at (Germany, Austria and Switzerland are not
inside eBay's category Europe). A listing is kept when ALL of these hold:
  - the country is clear: named in the title, else in the names of the listing's eBay categories
    (countries.py); a title naming a country outside the list is left out
  - mint, not used / hinged, not a lot, not a sheet (words of the theme jobs)
  - a Michel or Block number in the title is exactly one set of the list, in the same version:
    no letter in the title = the perforated set; "B" or "ungezähnt" = the imperforate one. A set of the list
    that is imperforate and has no letter exists only imperforate: then the title need not say it
  - the years in the title, if any, fit the year of issue (the Games can be up to 4 years later)
  - the price is in EUR and at or under the max price
Max price of a row: max_price, else 80 % of nominal_eur, else 80 % of a freestampcatalogue.com price (config
"shop_shares"; football: 60 % of every shop but kosel.com, key "other"), else the Michel rule (wantlist.max_price;
kosel.com prices too); never under 1 EUR. A row with none of these prices is sent with the Michel price it needs.
Config "email_max_eur" (football): a listing that costs more is never e-mailed, whatever its set is worth.
Job wwf: "price_share" = this share of the list price, whatever it is (under 1 EUR: 1 EUR). "match_by_year": a row without a
Michel number, or with "?" behind it ("690-693?"), is found by country + year of issue + a word of "title_words" in the title. type "sheet" = mini sheets are fine too.
"exclude_words" = no maximum cards, phone cards ...
"""

import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from .catalogue import YES, _num
from .core import DATA_DIR, ROOT, log, now_utc
from .countries import country_of, country_of_worldwide
from .matching import Ref, word_re
from .newer import _YEAR, read_title
from .wantlist import MIN_MAX, SHARE, max_price

COLLECTION_F = DATA_DIR / "collection" / "my_collection.csv"
YEARS_BEFORE, YEARS_AFTER = 1, 4          # medal winners: Games the year before; host cities: 4 years after
PRICED, UNPRICED = "Price known: at or under your max", "No price in the list: check the Michel price"
BY_YEAR = "Found by country and year, not by the Michel number: check the set"
_FRONT = re.compile(r"(Block )?([A-Z]) (\d+)(?: ([A-Z]))?(?:-([A-Z]) (\d+)(?: ([A-Z]))?)?")      # "A 106 B-F 106 B", "Block A 10 B"
_FRONT_IN_TITLE = re.compile(
    r"(?<![^\W\d_])(?:(?P<block>block|bloc|blok|bl)|michel|mi)[\s.\-]*(?:nr[\s.:]*)?(?P<fa>[A-Z])\s?(?P<a>\d{1,5})"
    r"(?:\s*[-–/]\s*(?P<fb>[A-Z])\s?(?P<b>\d{1,5}))?(?:\s?(?P<v>[AB]))?(?![\w])(?!\s*[-–/]\s*\d)", re.I)
_PART = re.compile(r"(Block )?(\d+)([A-Z]?)(?:-(\d+)([A-Z]?))?")
_LETTER_APART = re.compile(r"\s+([C-G]|I{1,3}|IV)(?!\w)")          # "1687-1691 D", "Block 198 I"; A, B, X, Y: matching.py
_IMPERF = word_re(["ungezähnt*", "ungez.", "ungez", "geschnitten*", "geschn.", "imperf*", "unperforated", "non dentelé*"])


@dataclass(frozen=True)
class ListedSet:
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
    sheet: bool = False    # a mini sheet (Kleinbogen) is fine too
    by_year: bool = False  # also found by country and year (no number, or a number with "?")
    stamps: int = 0        # how many stamps, 0 = not in the list


# -- the lists ----------------------------------------------------------------------------------
def parse_number(text: str):
    """"1686A-1696A", "Block 30B", "399, 401" -> (block, ranges, variant), or None."""
    m = _FRONT.fullmatch(text.strip())
    if m:                                                        # a letter in front is part of the number
        parts = _front_numbers(m[2], m[3], m[5], m[6])
        same = not m[5] or m[4] == m[7]
        return (bool(m[1]), parts, (m[4] or "").lower()) if parts and same else None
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


def _front_numbers(first, a, last=None, b=None):
    """"A 106-F 106" -> one range per stamp, A 106 = 100106, B 106 = 200106 ... (never a real number); None = not readable."""
    lo, hi = ord(first.upper()) - 64, ord((last or first).upper()) - 64
    if last and a != b:
        return None
    return tuple((n * 100000 + int(a),) * 2 for n in range(lo, hi + 1))


def _shop_share(shares, shop: str):
    """The share of a shop's price; None = the Michel rule (no shop, or a shop with null in the config)."""
    shares = shares or {}
    return shares.get(shop, shares.get("other")) if shop else None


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


def load_sets(nominal_share: float, path, collection=None, shop_shares=None, price_share=None, by_year=False) -> tuple:
    """-> ([ListedSet] still missing, Counter of the rows left out, state key of the list). The key changes
    when a row is added, wanted again or gets another max price -- not when a set is added to the collection."""
    have, sets, left, rows = load_collection(collection), [], Counter(), []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            r = {k: (v or "").strip() for k, v in r.items() if k}
            if r["wanted"].lower() not in YES:
                left["not wanted"] += 1
                continue
            number = r["michel"].rstrip("? ") if by_year else r["michel"]
            p = (False, (), "") if by_year and not number else parse_number(number)
            if p is None:
                left["number cannot be searched"] += 1
                continue
            block, ranges, variant = p
            imperf = r["imperforate"].lower() in YES
            given, nominal, michel = (_num(r[k]) for k in ("max_price", "nominal_eur", "michel_price"))
            source, value = ("max", michel or nominal) if given is not None else \
                ("nominal", nominal) if nominal is not None else ("price", michel) if michel is not None else ("", None)
            share = nominal_share if source == "nominal" else price_share or _shop_share(shop_shares, r["price_from"].lower())
            top = max_price(michel, value * share if share and source in ("nominal", "price") else given)[0]
            rows.append([r["country"], r["michel"] or r["year"], "only" if imperf and not variant else imperf, top])
            if ranges and _numbers(ranges) <= have.get((r["country"], block, imperf), set()):
                left["owned"] += 1
                continue
            sets.append(ListedSet(r["country"], int(r["year"]), number, block, ranges, variant, imperf,
                                   r["title"], source, value, r["price_from"], top, r["type"] == "sheet",
                                   by_year and number != r["michel"] or not ranges, int(_num(r["stamps"]) or 0)))
    return sets, left, "list:" + hashlib.sha256(json.dumps(rows).encode()).hexdigest()[:12]


# -- matching -----------------------------------------------------------------------------------
def version_ok(s: ListedSet, letter: str, imperf_word: bool) -> bool:
    if letter and letter == s.variant:
        return not (letter == "a" and imperf_word)
    if letter:                                                   # the list has no letter, the title has one
        return not s.variant and letter == ("b" if s.imperf else "a") and (s.imperf or not imperf_word)
    if s.imperf:
        return imperf_word or not s.variant                      # no letter in the list: exists only imperforate
    return not imperf_word and s.variant in ("", "a")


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


def find_by_year(years: list, imperf_word: bool, sets: list) -> list:
    """Rows without a Michel number or with an unsure one ("?"): the title has exactly one year, the year of issue."""
    return [(s, str(s.year)) for s in sets if s.by_year and set(years) == {s.year} and not imperf_word]


def read_listing(title: str, this_year: int) -> tuple:
    """-> (years in the title, Michel references with their version letter)."""
    first, refs = read_title(title, this_year)
    for m in _FRONT_IN_TITLE.finditer(title):                    # "Block A 10 A", "Mi. A 106-F 106"
        for n, _ in _front_numbers(m["fa"], m["a"], m["fb"], m["b"]) or ():
            refs.append(Ref(n, n, (m["v"] or "").lower(), bool(m["block"]), m[0]))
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


def hit_text(s: ListedSet, price: float, text: str) -> str:
    name = f"{s.country} {s.year} · {s.michel or 'no number'}{' imperforate' if s.imperf else ''} · {s.title}"
    if s.max_eur is None:
        return f"{name} · {needed_michel(price)} · title: “{text}”"
    kind = "nominal" if s.source == "nominal" else f"{s.price_from} price" if s.price_from else "Michel"
    value = f"{kind} {s.value:.2f} € · " if s.value is not None else ""
    return f"{name} · {value}max {s.max_eur:.2f} € · title: “{text}”"


def sets_job(job: dict, seen: list) -> tuple:
    """-> (job with its searches, sets, state keys). When the list was changed since the last run, all
    listings online are searched again (those already e-mailed stay out); else only new ones."""
    sets, left, key = load_sets(job["nominal_share"], ROOT / job["list"], shop_shares=job["shop_shares"],
                                price_share=job.get("price_share"), by_year=job.get("match_by_year", False))
    if job.get("email_max_eur"):                                 # another limit: look at everything again
        key += f":{job['email_max_eur']:g}"
    if job.get("full_search"):                                   # another text here: once more everything online
        key += f":{job['full_search']}"
    log.info(f"  [{job['name']}] {len(sets)} sets to look for; left out: "
             + (", ".join(f"{n} {why}" for why, n in left.most_common()) or "none"))
    search = {"category_ids": job["category_ids"], "first": key not in seen,
              "queries": [f"{w} {job['query']}" for w in job["search_words"]]}
    return dict(job, searches=[search]), sets, [key]


def sets_matches(job: dict, cfg: dict, found: dict, sets: list, this_year=None) -> list:
    """Priced sets first, then those without a price, then those found by the year; by country, cheapest first."""
    from .scanner import item_price, listing_row
    from .theme import compile_rules, is_sheet
    rules, this_year, keep = compile_rules(cfg), this_year or now_utc().year, []
    place = country_of_worldwide if job.get("worldwide") else country_of
    if job.get("match_by_year"):
        place = partial(country_of_worldwide, wwf=True)
    not_these, theme = word_re(job.get("exclude_words", [])), word_re(job.get("title_words", []))
    sheets_wanted = any(s.sheet for s in sets)
    by_country, why, unclear = {}, Counter(), Counter()
    for s in sets:
        by_country.setdefault(s.country, []).append(s)
    for item, _ in found.values():
        title, price = item.get("title", ""), item_price(item)
        names = [c.get("categoryName") or "" for c in item.get("categories") or []]
        years, refs = read_listing(title, this_year)
        reason, hits, year_only = None, [], False
        if price is None:
            reason = "no EUR price"
        elif rules.used.search(title) or not rules.mint.search(title):
            reason = "not mint"
        elif rules.lots.search(title) or (is_sheet(title, rules) and not sheets_wanted):
            reason = "lot / sheet"
        elif not_these.search(title):
            reason = "not stamps only"
        elif not refs and not (years and theme.search(title)):
            reason = "no Michel number"
        else:
            countries = place(title, names, rules.countries)
            if not countries:
                reason = "country not clear or not in the list"
                unclear[" > ".join(names[-2:]) or "no category name"] += 1
            else:
                pool = [s for c in countries for s in by_country.get(c, [])]
                hits = find_sets(refs, _IMPERF.search(title) is not None, years, pool)
                if not hits and theme.search(title):
                    hits = find_by_year(years, _IMPERF.search(title) is not None, pool)
                    year_only = bool(hits)
                reason = None if hits else "not a set of the list"
                if hits and is_sheet(title, rules):
                    hits = [h for h in hits if h[0].sheet]
                    reason = None if hits else "lot / sheet"
        if hits:
            priced = [h for h in hits if h[0].max_eur is not None and price <= h[0].max_eur + 1e-9]
            free = [h for h in hits if h[0].max_eur is None] if price <= job["unpriced_max_eur"] + 1e-9 else []
            hits = priced or free
            reason = None if hits else "too expensive"
            if hits and price > job.get("email_max_eur", price) + 1e-9:
                reason = "over the e-mail limit"
        why[reason or "match"] += 1
        if reason:
            continue
        section = BY_YEAR if year_only else PRICED if hits[0][0].max_eur is not None else UNPRICED
        row = listing_row(item, price, [hit_text(s, price, text) for s, text in hits], section)
        keep.append((((PRICED, UNPRICED, BY_YEAR).index(section), hits[0][0].country, price, title), row))
    log.info(f"  [{job['name']}] result: " + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing new"))
    if unclear:
        log.info(f"  [{job['name']}] eBay categories of the unclear ones: "
                 + ", ".join(f"{n} {c}" for c, n in unclear.most_common(8)))
    return [row for _, row in sorted(keep, key=lambda k: k[0])]
