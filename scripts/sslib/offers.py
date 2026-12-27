"""offers.py -- the cheapest Delcampe offers for the sets of a list (job type "delcampe": job "wwf_delcampe").

Sellers there use Michel, Yvert, Scott or Stanley Gibbons, so an offer is matched like this:
  - the country is clear from the title (countries.py; French, Italian, Spanish, Dutch names too)
  - a Michel number ("Mi" before it) must be exactly the set: another Michel number = another set, left out. Only a
    row whose own number is missing or unsure ("690-693?") is still found by country and year
  - no Michel number: country + exactly one year in the title = the year of issue. Numbers of other catalogues are
    not compared; only another count of stamps is left out ("YT 316/17", "YT 316" or "2v" for a set of 4). Two sets
    of the list from the same country and year: only with the Michel number or the count of stamps
  - unused, no first day cover / maximum card / proof / lot; imperforate only when the list says so
  - sheets only for rows of type "sheet", blocks only for rows of type "block"
  - at or under the max price of the row (setlist.py); a row without a price: up to "unpriced_max_eur"
Of what is left, each set gets its "per_set" cheapest offers. An offer without a Michel number and without "WWF" in its
title is only in Delcampe's WWF category: it is used when the set has no surer offer. Many sellers offer one stamp of a
set without saying so ("Jersey 1989 WWF butterfly", 0.20 EUR): the e-mail says when a title does not tell that the set is
complete, and when none of the cheapest does, the cheapest one that does is added. New offers only are e-mailed.
"""

import re
from collections import Counter
from functools import partial

from .core import ROOT, log, now_utc
from .countries import country_of_worldwide
from .delcampe import read_category
from .football_titles import own_number, season_end
from .matching import word_re
from .setlist import YEARS_AFTER, YEARS_BEFORE, _numbers, find_sets, load_sets, needed_michel, read_listing
from .theme import compile_rules

OVER = "OVER YOUR LIMIT"
TOLERANCE = 1.015          # converted prices: Delcampe's exchange rate is a little different from the ECB's
NUMBER, TITLE, CATEGORY = "Michel number {}", "country + year, WWF in the title", \
    "country + year only, WWF from Delcampe's category: check the picture"
OWN = "number {} in the title, the catalogue is not named: check the picture"
INCOMPLETE = " · the title does not say that the set is complete"
_MICHEL = re.compile(r"(?<![^\W\d_])(?:michel|mich|mi)[\s.:#\-]*(?:(?:n[°ºor]s?|nos|numbers?|numero)(?![^\W\d_])[\s.:#]*)?(?=\d)", re.I)
_WRAPPED = re.compile(r"(?<!\d)(\d{2,5})(\s?[-–/]\s?)(\d{1,4})(?!\d)")
_OTHER_NUMBER = re.compile(
    r"(?<![^\W\d_])(?:yvert(?:\s*(?:et|&|e)\s*tellier)?|y\s?[&.]?\s?t|yv|scott|sc|s\.?g|sn|stanley\s?gibbons|gibbons|unificato|sassone|"
    r"edifil|cob|n[°ºor]s?|nos)(?![^\W\d_])[\s.:#]*(?:n[°ºor]s?(?![^\W\d_])[\s.:#]*)?(\d{1,5})(?!\d)(?:\s?(?:-|–|/|\\|à|al|t/m)\s?(\d{1,5})(?!\d))?", re.I)
_COUNT = re.compile(r"(?<![\w.,])(\d{1,2})\s?(?:v|w|val|vals|valeurs?|valori|valores|values?|werte|stamps?|timbres?|francobolli|sellos?|zegels|tp)\.?(?![^\W\d_])|(?<![^\W\d_])single(?![^\W\d_])", re.I)
_YEARS = re.compile(r"(?<!\d)(?:19|20)\d\d\s?[-–/]\s?\d\d(?!\d)")               # "1988-89": a collection
_ONE = re.compile(r"(?:y|n[°º])", re.I)                                           # Yvert: one number = one stamp; Scott: 1404 a-d = four
_MORE = re.compile(r"[a-z]|\s?[,+/\-]\s?\d|\s\d", re.I)                             # "YT 499 500 501 502", "743A/D"
_VALUE = re.compile(r"(?<![^\W\d_])(?:michel|mich|mi)[\s.:]*\d+(?:[.,]\d+)?\s?(?:€|eur\w*)", re.I)     # "MICHEL 16 EURO": a price
_FOUR = re.compile(r"\bblo(?:c|ck|k)s? (?:(?:of|de|van) (?:4|four|quatre|vier)\b|2\s?x\s?2)", re.I)   # printed together: the set
_COMPLETE = word_re(["Set", "Serie*", "Série*", "Satz", "Complet*", "Komplet*", "Compleet", "Strip*", "Bande", "Se-tenant", "Se tenant"])
_HOLOGRAM, _OVERPRINT = word_re(["Hologram*", "Holo"]), word_re(["Overprint*", "Ovpt", "Surcharg*", "Aufdruck*", "Soprastamp*", "Sovrastamp*"])


def read_title(title: str, this_year: int) -> tuple:
    """-> (years, Michel references, stamps counted by the numbers of another catalogue or None)."""
    title = _MICHEL.sub("Mi ", title)
    title = re.sub(r"(?<=Mi )[\d\s,\-–/]+", lambda m: _WRAPPED.sub(_unwrap, m[0]), title)
    count = 0
    for m in _OTHER_NUMBER.finditer(title):
        if m[2]:
            count += _unwrap_end(m[1], m[2]) - int(m[1]) + 1
        elif _ONE.match(m[0]) and not _MORE.match(title, m.end()) and not 1960 <= int(m[1]) <= this_year:
            count += 1
    years, refs = read_listing(_OTHER_NUMBER.sub(" ", title), this_year)
    return years or read_listing(title, this_year)[0], refs, count or None    # "... YVERT ET TELLIER 1988"


def _unwrap_end(a: str, b: str) -> int:
    """"316/19" -> 319, "1299-02" -> 1302."""
    if len(b) >= len(a):
        return int(b)
    end = int(a[:len(a) - len(b)] + b)
    return end if end >= int(a) else end + 10 ** len(b)


def _unwrap(m) -> str:
    return f"{m[1]}-{_unwrap_end(m[1], m[3])}"


class Words:
    def __init__(self, job: dict, cfg: dict):
        r = compile_rules(cfg)
        self.countries, self.sheet, self.block = r.countries, word_re(cfg["theme_rules"]["sheets"] + job["sheet_words"]), \
            word_re(cfg["theme_rules"]["blocks"] + job["block_words"])
        self.unused, self.hinged = word_re(job["never_hinged_words"]), word_re(cfg["theme_rules"]["used"] + job["used_words"])
        self.lots, self.imperf = word_re(cfg["theme_rules"]["lots"] + job["lot_words"]), word_re(job["imperf_words"])
        self.football, self.number_only = job.get("titles") == "football", job.get("number_only", [])
        self.ignore = word_re(job.get("ignore_words", []))
        self.exclude, self.theme = word_re(job["exclude_words"]), word_re(job["title_words"])


def _form_ok(s, title: str, w: Words, by_number: bool) -> bool:
    """Set, sheet or block, hologram and overprint: is it the thing in the list?"""
    if s.sheet:
        return True
    if s.block:
        return by_number or w.block.search(title) is not None
    if w.sheet.search(title) or (not by_number and w.block.search(title)):
        return False
    return by_number or all((rx.search(s.title) is None) == (rx.search(title) is None) for rx in (_HOLOGRAM, _OVERPRINT))


def find(title: str, by_country: dict, w: Words, this_year: int, narrow=None) -> tuple:
    """-> (set or None, how it was found, or why not). narrow(sets) -> the ones that fit what else is known of the offer
    (only for a match by country and year)."""
    clean = _VALUE.sub(" ", w.ignore.sub(" ", w.unused.sub(" ", title)))
    clean = season_end(clean) if w.football else clean
    if w.hinged.search(clean):
        return None, "used / hinged / cover"
    if w.lots.search(clean) or _YEARS.search(_OTHER_NUMBER.sub(" ", clean)) and not _MICHEL.search(clean):
        return None, "lot"
    if w.exclude.search(clean):
        return None, "not stamps only"
    pool = [s for c in country_of_worldwide(clean, [], w.countries, wwf=True, delcampe=True, hosts=w.football) for s in by_country.get(c, [])]
    if not pool:
        return None, "country not clear or not in the list"
    years, refs, count = read_title(clean, this_year)
    imperf = w.imperf.search(clean) is not None
    form = _FOUR.sub(" ", clean)
    hits = [(s, t) for s, t in find_sets(refs, imperf, years, pool) if _form_ok(s, form, w, True)]
    if hits:
        return (hits[0][0], NUMBER.format(hits[0][0].michel)) if len(hits) == 1 else (None, "more than one set")
    if w.football and not refs:
        near = [s for s in pool if any(s.year - YEARS_BEFORE <= y <= s.year + YEARS_AFTER for y in years)]
        hits = [s for s in near if own_number(clean, s, imperf) and _form_ok(s, form, w, True)]
        if hits:
            return (hits[0], OWN.format(hits[0].michel)) if len(hits) == 1 else (None, "more than one set")
    if w.number_only and all(s.country in w.number_only for s in pool):
        return None, "country with too many sets, no number of the list"
    if len(set(years)) != 1:
        return None, "no year or more than one"
    pool = [s for s in pool if s.year == years[0] and (s.by_year or not refs) and s.country not in w.number_only]
    if not pool:
        return None, "not a set of the list"
    if imperf:
        pool = [s for s in pool if s.imperf]
    else:                                                        # the imperforate version of a set that exists perforated too
        pool = [s for s in pool if not (s.imperf and s.variant)]
    pool = narrow(pool) if narrow else pool
    counts = [int(m[1] or 1) for m in _COUNT.finditer(clean)] + ([count] if (count or 0) > 1 else []) \
        + ([sum(r.end - r.start + 1 for r in refs)] if refs else [])
    if count == 1 and not counts and not _COMPLETE.search(clean):
        counts = [1]
    pool = [s for s in pool if _form_ok(s, form, w, False) and not (s.stamps and any(n != s.stamps for n in counts))]
    small = min(pool, key=lambda s: s.stamps, default=None)
    if len(pool) > 1 and all(s.ranges and small.ranges and _numbers(small.ranges) <= _numbers(s.ranges) for s in pool):
        pool = [small]                                           # "538-541" is a part of "538-543": the shorter one
    if len(pool) != 1:
        return None, "more than one set" if pool else "another form or not complete"
    complete = pool[0].stamps == 1 or max(counts, default=0) > 1 or _COMPLETE.search(clean) or _FOUR.search(clean)
    return pool[0], (TITLE if w.theme.search(title) else CATEGORY) + ("" if complete else INCOMPLETE)


def limit_of(s, job: dict) -> float:
    return s.max_eur if s.max_eur is not None else job["unpriced_max_eur"]


def too_expensive(s, eur: float, job: dict) -> bool:
    return eur > limit_of(s, job) * TOLERANCE + 0.005


def cheapest(offers: list, sets: list, job: dict, cfg: dict, this_year: int, any_price: bool = False, narrow=None) -> tuple:
    """-> ([(set, [(place by price, offer, how)], offers in all)] in the order of the list, Counter of the reasons)."""
    w, by_country, by_set, why, seen = Words(job, cfg), {}, {}, Counter(), set()
    for s in sets:
        by_country.setdefault(s.country, []).append(s)
    for o in sorted(offers, key=lambda o: (o["eur"] or 0, o["id"])):
        if (o["title"], o["shown"]) in seen:                     # the same seller, the same set several times
            why["the same offer again"] += 1
            continue
        seen.add((o["title"], o["shown"]))
        s, how = (None, "price not readable") if o["eur"] is None else find(o["title"], by_country, w, this_year, narrow and partial(narrow, o))
        if s and not any_price and too_expensive(s, o["eur"], job):
            s, how = None, "too expensive"
        why["match" if s else how] += 1
        if s:
            by_set.setdefault(s, []).append((o, how))
    out = []
    for s in sorted(by_set, key=lambda s: (s.country, s.year, s.michel)):
        rows = [(i, *x) for i, x in enumerate([x for x in by_set[s] if CATEGORY not in x[1]] or by_set[s], 1)]
        best = rows[:job["per_set"]]
        if job.get("per_unsure") is not None:                    # single stamps never take the places of complete sets
            best = sorted([x for x in rows if INCOMPLETE not in x[2]][:job["per_set"]] + [x for x in rows if INCOMPLETE in x[2]][:job["per_unsure"]],
                          key=lambda x: x[0])
        elif all(INCOMPLETE in how for _, _, how in best):
            best += [x for x in rows if INCOMPLETE not in x[2]][:1]
        out.append((s, best, len(rows)))
    return out, why


def set_name(s, job: dict) -> str:
    name = f"{s.country} {s.year} · {s.michel + ('?' if s.by_year else '') if s.michel else 'no number'} · {s.title or '-'}"
    if s.max_eur is None:
        return f"{name} · no price in your list: up to {job['unpriced_max_eur']:.2f} €"
    value = f" · {s.price_from or 'Michel'} price {s.value:.2f} €" if s.value is not None else ""
    return f"{name}{value} · max {s.max_eur:.2f} €"


def rows_of(best: list, job: dict, sent: dict) -> list:
    """The rows of the e-mail: result of `cheapest` without the offers in `sent`."""
    matches = []
    for s, offers, total in best:
        for place, o, how in offers:
            if o["id"] in sent:
                continue
            hits = [f"no. {place} of {total} by price · found by {how.replace('WWF', job.get('theme_name', 'WWF'))}"]
            if s.max_eur is None:
                hits.append(needed_michel(o["eur"]))
            if too_expensive(s, o["eur"], job):              # only when one seller is shown (delcampe_seller.py)
                hits.append(OVER)
            matches.append({"item_id": o["id"], "title": o["title"], "price": o["eur"], "theme": set_name(s, job), "url": o["url"],
                            "buying": f"{'Auction, price now' if o['auction'] else 'Fixed price'} · {o['shown']}", "end": None,
                            "hits": hits})
    return matches


def offers_job(job: dict, cfg: dict, sent: dict, session=None, this_year=None) -> dict:
    """Result like scanner.scan_job; "online" = offers e-mailed earlier that are still there (they stay remembered)."""
    sets, left, _ = load_sets(job["nominal_share"], ROOT / job["list"], shop_shares=job["shop_shares"],
                              price_share=job["price_share"], by_year=True)
    log.info(f"  [{job['name']}] {len(sets)} sets to look for; left out: "
             + (", ".join(f"{n} {reason}" for reason, n in left.most_common()) or "none"))
    top = max([job["unpriced_max_eur"]] + [s.max_eur for s in sets if s.max_eur is not None])
    got = read_category(job, top * TOLERANCE, session)
    best, why = cheapest(list(got["offers"].values()), sets, job, cfg, this_year or now_utc().year)
    log.info(f"  [{job['name']}] result: " + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing read"))
    matches = rows_of(best, job, sent)
    note = f"New offers among the {job['per_set']} cheapest of each set, cheapest first. Shipping is not included."
    if got["up_to"] is not None and got["up_to"] < top:
        note += f" NOT COMPLETE: only the offers up to {got['up_to']:.2f} € could be read."
    return {"entries": len(sets), "checked": len(got["offers"]), "matches": matches, "errors": [got["error"]] if got["error"] else [],
            "totals": {}, "queries": [], "note": note, "online": [i for i in got["offers"] if i in sent]}
