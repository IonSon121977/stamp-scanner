"""delcampe_romania.py -- job "romania_delcampe": the Romania want list (data/wantlist/romania.csv) on Delcampe. On request only.

Same list, max prices and year check as the job "romania" on eBay; same rules for reading as the other jobs on Delcampe (delcampe.py).
Every category of the config is read up to the highest max price of its sets; later only the offers added since then. When a number or
max price in the list was changed (or "Send everything again"), everything is read again. READ_F remembers what was read when.
An offer fits a row when ALL of these hold (owner, 28 Dec 2026):
  - unused, with or without hinge; not without gum "(*)", no cover, lot, proof ... Categories that are not only for unused stamps: a mint word too
  - the Michel number of the title is exactly the row's, in the same version (matching.py); sheets only for sheets
  - a block: "Michel" before it, or no other catalogue in the title and "Michel" or the right year ("YT Bloc 117" is another block)
  - years in the title: one is the year of issue, at most one year beside it
  - number without the word Michel ("Rumänien 2838-2839 postfrisch 1970"): only with the right year, no other catalogue and
    not in a French title (those use Yvert numbers); "check the picture"
"""

import re
import time
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from math import ceil
from types import SimpleNamespace

import requests

from .core import DOCS_DATA_DIR, ROOT, load_json, log, now_utc, parse_utc, save_json
from .delcampe import DelcampeError, open_site, read_category
from .football_titles import _CATALOGUE, own_number
from .matching import _same_version, word_re
from .offers import _MICHEL, OVER, TOLERANCE, read_title
from .scanner import _MICHEL_WORD, list_key, value_text, year_fits
from .wantlist import PAIR, load_csv

READ_F = DOCS_DATA_DIR / "romania_delcampe.json"
MICHEL = "Michel number"
UNNAMED = "the number in the title, the catalogue is not named: check the picture"
_BLOCK_NR = re.compile(r"(?<![^\W\d_])(?:block|bloc|blok|blk|bl)[\s.]*(?:n[°ºor]s?[\s.:°º]*|#\s*)(?=\d)", re.I)
_MICHEL_BLOCK = r"(?<![^\W\d_])(?:michel|mich|mi)[\s.:#\-]*(?:n[°ºor]s?[\s.:°º]*)?(?:block|bloc|blok|blk|bl)[\s.]*0*{}(?!\d)"
_FRENCH = re.compile(r"roumanie|roumaine?s?", re.I)               # with no catalogue named it is Yvert ("Roumanie 1972 BL 100 Sauvez Venise")
_Y_T = re.compile(r"(?<![^\W\d_])y\s?/\s?t(?![^\W\d_])", re.I)
_NO_GUM_SIGN = re.compile(r"\(\s*\*\s*\)")
_HINGE_SIGN = re.compile(r"(?<!\*)\*(?!\*)")


class Words:
    def __init__(self, job: dict, cfg: dict):
        base = next(j for j in cfg["jobs"] if j["name"] == job["words_from"])
        hinged = job["hinged_words"]                             # fine here, not in the other jobs on Delcampe
        self.never_hinged, self.hinged = word_re(base["never_hinged_words"]), word_re(hinged + ["Falz*", "MH", "LHM"])
        self.used = word_re(cfg["words"]["used"] + [w for w in base["used_words"] if w not in hinged])
        self.lots, self.exclude = word_re(cfg["theme_rules"]["lots"] + base["lot_words"]), word_re(base["exclude_words"])
        self.no_gum, self.mint = word_re(job["no_gum_words"]), word_re(cfg["words"]["mint"] + job["mint_words"])
        self.sheet, self.zf = word_re(cfg["theme_rules"]["sheets"] + base["sheet_words"]), word_re(cfg["words"]["zf"])


def by_number(entries: list) -> dict:
    index = {}
    for e in entries:
        index.setdefault((e.kind == "Block", e.start, e.end), []).append(e)
    return index


def _block_ok(e, title: str, years: list) -> str:
    """How sure is it that this is the block number of Michel? "" = it is not."""
    if re.search(_MICHEL_BLOCK.format(e.start), title, re.I):
        return MICHEL
    if _CATALOGUE.search(title) or _Y_T.search(title):
        return ""
    return MICHEL if _MICHEL_WORD.search(title) else UNNAMED if years and not _FRENCH.search(title) else ""


def find(title: str, url: str, index: dict, w: Words, this_year: int) -> tuple:
    """-> ([(row, how it was found)], why not)."""
    clean = w.never_hinged.sub(" ", title)
    if w.used.search(clean):
        return [], "used / cover"
    if w.no_gum.search(clean) or _NO_GUM_SIGN.search(clean):
        return [], "without gum"
    if w.lots.search(clean):
        return [], "lot"
    if w.exclude.search(clean):
        return [], "not stamps only"
    if "/unused-stamps" not in url and clean == title and not w.mint.search(title):
        return [], "not said that it is unused"
    clean = _MICHEL.sub("Mi ", _BLOCK_NR.sub("Block ", clean))
    years, refs, _ = read_title(clean, this_year)
    hits, right_number, sheet = [], False, w.sheet.search(clean) is not None
    for r in refs:
        if r.block and r.variant in ("i", "ii"):                 # "Block 624 I": one of the two types, no version letter
            r = replace(r, variant="")
        for e in index.get((r.block, r.start, r.end), []):
            if not _same_version(e, r, clean) or not _kind_ok(e, clean, sheet, w):
                continue
            right_number = True
            how = _block_ok(e, clean, years) if r.block else MICHEL
            if how and year_fits(e, years):
                hits.append((e, how))
    if not hits and years and not _FRENCH.search(clean) and not any(not r.block for r in refs):
        hits = [(e, UNNAMED) for (block, a, b), rows in index.items() if not block and str(a) in clean for e in rows
                if e.year and year_fits(e, years) and _kind_ok(e, clean, sheet, w) and own_number(clean, SimpleNamespace(ranges=((a, b),), block=False, variant=e.variant.lower(), imperf=False), False)]
    both = {(e.start, e.end) for e, _ in hits if e.extra == PAIR}
    hits = [h for h in dict.fromkeys(hits) if h[0].extra == PAIR or not (h[0].kind == "Block" and (h[0].start, h[0].end) in both)]
    return hits, "" if hits else "another year or catalogue" if right_number else "not a number of the list"


def _kind_ok(e, title: str, sheet: bool, w: Words) -> bool:
    return e.kind == "Block" or (sheet == (e.kind == "Kleinbogen") and (w.zf.search(title) is not None) == (e.extra.lower() == "zf"))


def too_expensive(e, eur: float) -> bool:
    return eur > e.max_eur * TOLERANCE + 0.005


def cheapest(offers: list, entries: list, job: dict, cfg: dict, this_year: int, any_price: bool = False) -> tuple:
    """-> ([(row, [(place by price, offer, how)], offers in all)] in the order of the list, Counter of the reasons)."""
    w, index, by_row, why, seen = Words(job, cfg), by_number(entries), {}, Counter(), set()
    for o in sorted(offers, key=lambda o: (o["eur"] or 0, o["id"])):
        if (o["title"], o["shown"]) in seen:                     # the same seller, the same set several times
            why["the same offer again"] += 1
            continue
        seen.add((o["title"], o["shown"]))
        hits, reason = ([], "price not readable") if o["eur"] is None else find(o["title"], o["url"], index, w, this_year)
        fits = [h for h in hits if any_price or not too_expensive(h[0], o["eur"])]
        why["match" if fits else "too expensive" if hits else reason] += 1
        for e, how in fits:
            by_row.setdefault(e, []).append((o, how + (" · with hinge" if w.hinged.search(w.never_hinged.sub(" ", o["title"])) or _HINGE_SIGN.search(o["title"]) else "")))
    out = []
    for e in (e for e in entries if e in by_row):
        rows = [(i, *x) for i, x in enumerate(by_row[e], 1)]
        sure, unsure = [x for x in rows if UNNAMED not in x[2]], [x for x in rows if UNNAMED in x[2]]
        out.append((e, sorted(sure[:job["per_set"]] + unsure[:job["per_unsure"]], key=lambda x: x[0]), len(rows)))
    return out, why


def rows_of(best: list, sent: dict) -> list:
    """The rows of the e-mail: result of `cheapest` without the offers in `sent`."""
    matches = []
    for e, offers, total in best:
        name = f"{e.michel} · {e.description} · {value_text(e)} · max {e.max_eur:.2f} €" + (f" · CHECK: {e.check}" if e.check else "")
        matches += [{"item_id": o["id"], "title": o["title"], "price": o["eur"], "theme": name, "url": o["url"], "end": None,
                     "buying": f"{'Auction, price now' if o['auction'] else 'Fixed price'} · {o['shown']}",
                     "hits": [f"no. {place} of {total} by price · found by {how}"] + [OVER] * too_expensive(e, o["eur"])}
                    for place, o, how in offers if o["id"] not in sent]
    return matches


def limit_of(category: dict, entries: list) -> float:
    """The highest max price of the sets that can be in this category; 0 = none."""
    a, b = category.get("years", (0, 9999))
    return max((e.max_eur for e in entries if (e.kind == "Block" or not category.get("blocks")) and (not e.year or a - 1 <= e.year <= b + 1)), default=0)


def romania_job(job: dict, cfg: dict, sent: dict, session=None) -> dict:
    """Result like scanner.scan_job; job["again"] = read and e-mail everything again. "after_mail": remembers what was read."""
    entries, s, now = load_csv(ROOT / job["wantlist"]), session or requests.Session(), job.get("now") or now_utc()
    memory, key = load_json(READ_F, {}), list_key(entries)
    read = dict(memory.get("read", {})) if memory.get("list") == key else {}                     # another list: everything again
    offers, error, cut, partly = {}, None, [], 0
    log.info(f"  [{job['name']}] {len(entries)} sets to look for")
    try:
        opened = open_site(s)
    except DelcampeError as e:
        opened, error = None, f"Delcampe: {e}"
    for c in job["categories"] if opened else []:
        path, top = c["path"], limit_of(c, entries) * TOLERANCE
        if not top:
            continue
        since = None if job.get("again") else parse_utc(read.get(path))
        days = ceil((now - since) / timedelta(days=1)) + 1 if since else 0
        log.info(f"  [{job['name']}] {path}: " + (f"only offers of the last {days} days" if days else f"all offers up to {top:.2f} EUR"))
        got = read_category(dict(job, category=job["category"] + path + "/", may_be_empty=True), top, s, days=days, opened=opened)
        offers.update(got["offers"])
        if got["error"]:
            error = f"{got['error']} ({path})"
            break
        if got["up_to"] is not None and got["up_to"] < top:       # Delcampe shows only the first 10,000 offers
            cut.append(f"{path} only up to {got['up_to']:.2f} €")
        partly += bool(days)
        read[path] = now.isoformat(timespec="seconds")
    best, why = cheapest(list(offers.values()), entries, job, cfg, now.year)
    log.info(f"  [{job['name']}] {len(offers)} offers read; result: " + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing read"))
    note = f"New offers among the {job['per_set']} cheapest of each set. Shipping is not included. For an auction it is the price now."
    if partly:
        note += " Only the offers added since the last run were read."
    if cut:
        note += f" NOT COMPLETE: {', '.join(cut)} could be read."
    return {"entries": len(entries), "checked": len(offers), "matches": rows_of(best, sent), "errors": [error] if error else [], "totals": {}, "queries": [],
            "note": note, "site": "delcampe.net", "online": [i for i in offers if i in sent], "after_mail": lambda: save_json(READ_F, {"list": key, "read": read})}
