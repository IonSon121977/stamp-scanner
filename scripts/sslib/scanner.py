"""scanner.py -- one job: search eBay, drop listings already e-mailed, match the rest.

Eleven kinds of job (config "type"):
  wantlist          -- match Michel numbers against the owner's list (matching.py)
  theme             -- mint sets of a theme, max price, cheapest first (theme.py)
  catalogue_wanted  -- the rows marked wanted in the owner's country lists (read only), searched
                       in each country's own ebay.at category
  newer             -- sets issued after the last year of the want list, minus the owned ones (newer.py)
  sets              -- sets of a list the owner does not have: jobs olympic, football and wwf (setlist.py)
  delcampe          -- the cheapest Delcampe offers for the sets of a list: job wwf_delcampe (offers.py), no eBay
  delcampe_olympic  -- the same for the Olympic list, by years: job olympic_delcampe (delcampe_olympic.py), no eBay
  delcampe_football -- the same for the football list: job football_delcampe (delcampe_football.py), no eBay
  delcampe_romania  -- the Romania want list on Delcampe: job romania_delcampe (delcampe_romania.py), no eBay
  stickers          -- missing Panini stickers on ebay.at and ebay.it: job stickers (sticker_job.py)
"""

import hashlib
import re

from .core import ROOT, log, now_utc
from .ebay_api import EbayError
from .matching import Words, compile_words, match_listing, used_re, word_re
from .wantlist import load_csv


def item_price(item: dict):
    """EUR price to compare: the current bid for auctions, else the listing price. None if not EUR."""
    p = item.get("price")
    if "AUCTION" in (item.get("buyingOptions") or []) and item.get("currentBidPrice"):
        p = item["currentBidPrice"]
    if not p or p.get("currency") != "EUR":
        return None
    try:
        return float(p["value"])
    except (KeyError, TypeError, ValueError):
        return None


def buying_label(item: dict) -> str:
    opts = item.get("buyingOptions") or []
    parts = [name for key, name in (("AUCTION", "Auction"), ("FIXED_PRICE", "Buy it now")) if key in opts]
    return " + ".join(parts) or "-"


def searches_of(job: dict) -> list:
    """[(theme or None, category, query, first)] for every eBay call; first = never searched before."""
    out = []
    for s in job["searches"]:
        for q in s.get("queries") or [""]:
            out.append((s.get("theme"), s["category_ids"], q, s.get("first", False)))
    return out


def collect(job: dict, search, sent: dict, cutoff=None) -> tuple:
    """-> ({item id: (item, {themes of the searches that found it})}, errors, totals).
    Listings already e-mailed are left out."""
    found, errors, totals = {}, [], {}
    for theme, category, q, first in searches_of(job):
        label = f"{q or '(all)'} in {category}"
        try:
            items, info = search(q, category, None if first else cutoff)
        except EbayError as e:
            errors.append(f"search {label}: {e}")
            continue
        totals[label] = info.get("total", 0)
        for it in items:
            iid = it.get("itemId")
            if iid and iid not in sent:
                found.setdefault(iid, (it, set()))[1].add(theme)
    return found, errors, totals


def listing_row(item: dict, price, hits: list, theme=None) -> dict:
    return {"item_id": item["itemId"], "title": item.get("title", ""), "price": price, "theme": theme,
            "buying": buying_label(item), "end": item.get("itemEndDate", ""),
            "url": item.get("itemWebUrl", ""), "hits": hits}


def list_key(entries: list, *more) -> str:
    """Changes when a number or max price of the want list is changed, not with the order or a description."""
    rows = sorted(f"{e.michel}|{e.kind}|{e.max_eur:.2f}" for e in entries)
    return "list:" + hashlib.sha256("\n".join([*map(str, more), *rows]).encode()).hexdigest()[:12]


def wantlist_job(job: dict, search) -> tuple:
    """-> (job, search, entries, state keys, searches that eBay cut short). When a number or max price of the list was
    changed since the last run (or auctions were switched on), everything online is searched once more, else only new listings."""
    entries, short = load_csv(ROOT / job["wantlist"]), []
    key = list_key(entries, job.get("auctions", False))
    first = key not in job.get("seen", [])
    log.info(f"  [{job['name']}] {len(entries)} sets to look for; " + ("the list was changed: everything online" if first else "new listings only"))

    def counted(q, category, cutoff):
        items, info = search(q, category, cutoff)
        if cutoff is None and len(items) < info.get("total", 0):
            short.append(f"the newest {len(items)} of {info['total']}")
            log.warning(f"  [{job['name']}] not complete: only {short[-1]} listings could be read")
        return items, info
    return dict(job, searches=[dict(s, first=first) for s in job["searches"]]), counted, entries, [key], short


def wantlist_note(job: dict, short: list) -> str:
    return ("Prices at or under your max price." + (" For an auction it is the price now: it can still go up." if job.get("auctions") else "")
            + (f" NOT COMPLETE: eBay shows only {', '.join(short)} listings." if short else ""))


def value_text(e) -> str:
    return f"nominal {e.nominal_ron:.2f} RON" if e.nominal_ron is not None else michel_eur(e)


def year_fits(e, years: list) -> bool:
    """A title may be one year off; without a year in the title or in the list there is nothing to compare."""
    return not e.year or not years or any(abs(y - e.year) <= 1 for y in years)


_MICHEL_WORD = re.compile(r"(?<![^\W\d_])mi(?:ch(?:el)?)?(?:nr)?(?![^\W\d_])", re.I)


def only_block(e, title: str, years: list) -> bool:
    """"... MNH OG Block 10" with neither "Michel" nor a year: mostly ten stamps, not Block 10 (owner, 28 Dec 2026: leave out)."""
    return e.kind == "Block" and not years and not _MICHEL_WORD.search(title)


def wantlist_matches(job: dict, cfg: dict, found: dict, entries: list) -> list:
    from .setlist import read_listing
    words, matches, other_year, unclear = compile_words(cfg), [], 0, 0
    for item, _ in found.values():
        price = item_price(item)
        hits = match_listing(item.get("title", ""), price, entries, job.get("country_words", []), words)
        if hits:
            years = read_listing(item.get("title", ""), now_utc().year)[0]
            other_year += not any(year_fits(e, years) for e, _ in hits)
            hits = [h for h in hits if year_fits(h[0], years)]
            clear = [h for h in hits if not only_block(h[0], item.get("title", ""), years)]
            unclear += bool(hits) and not clear
            hits = clear
        if hits:
            matches.append(listing_row(item, price, [
                f"{e.michel} · {e.description} · {value_text(e)} · max {e.max_eur:.2f} € · title: “{text}”"
                + (f" · CHECK: {e.check}" if e.check else "") for e, text in hits]))
    if other_year:
        log.info(f"  [{job['name']}] {other_year} left out: right number, but the title names another year")
    if unclear:
        log.info(f"  [{job['name']}] {unclear} left out: only \"Block\" and a number, without Michel or a year")
    return matches


def michel_eur(e) -> str:
    """The Michel price from the owner's list, for the e-mail."""
    return f"Michel {e.michel_eur:.2f} €" if e.michel_eur is not None else "Michel price -"


def theme_words(cfg: dict) -> Words:
    """Mint / used words of the theme jobs, with the Kleinbogen / Zf words of the want lists."""
    t, w = cfg["theme_rules"], cfg["words"]
    return Words(word_re(t["mint"]), used_re(t["used"]), word_re(w["kleinbogen"]), word_re(w["zf"]))


def country_search(key: str, country: dict, *queries) -> dict:
    word = country.get("search", "")                        # e.g. Bosnia: Europe category + "Bosnien"
    return {"theme": key, "category_ids": country["category_id"],
            "queries": [f"{word} {q}" if word else q for q in queries]}


def wanted_job(job: dict, seen: list) -> tuple:
    """-> (job with its searches, {country: [Entry]}, problems, state keys). One search per country that
    has wanted rows, in its own category, for new listings. A row not in `seen` (new, or its max price
    was changed) also gets one search for its number in all listings already online.
    A country without category_id is reported and not searched."""
    from .catalogue import load_countries, wanted_entries
    countries = load_countries()
    entries, problems = wanted_entries(countries=countries)
    searches, keys = [], []
    for key in sorted(entries):
        if not countries[key].get("category_id"):
            problems.append(f"{key}.csv: no eBay category_id for {countries[key]['label']} in "
                            f"config/countries.json - not searched")
            del entries[key]
            continue
        searches.append(country_search(key, countries[key], job["query"]))
        for e in entries[key]:
            row = f"{key}:{e.michel}:{e.max_eur:.2f}"
            keys.append(row)
            if row not in seen:
                searches.append(dict(country_search(key, countries[key], f"{e.start} {job['query']}"), first=True))
    return dict(job, searches=searches), entries, problems, keys


def wanted_matches(entries: dict, cfg: dict, found: dict) -> list:
    """The country of a listing is the country whose category search found it."""
    from .catalogue import load_countries
    from .theme import compile_rules, is_sheet
    countries, words, rules = load_countries(), theme_words(cfg), compile_rules(cfg)
    matches = []
    for item, tags in found.values():
        title, price = item.get("title", ""), item_price(item)
        if is_sheet(title, rules):
            continue
        for key in sorted(t for t in tags if t in entries):
            hits = match_listing(title, price, entries[key], [], words)
            if hits:
                matches.append(listing_row(item, price, [
                    f"{countries[key]['label']} {e.michel} · {e.description} · {michel_eur(e)} · max {e.max_eur:.2f} € · "
                    f"title: “{text}”" for e, text in hits]))
                break
    return matches


def scan_job(job: dict, cfg: dict, search, sent: dict, cutoff=None) -> dict:
    """search(query, category, cutoff) -> (items, info); job types "delcampe...": the HTTP session or None;
    job type "stickers": a sticker_job.Ebay.
    Returns counts, matches and errors."""
    if job["type"] == "delcampe":
        from .offers import offers_job
        return offers_job(job, cfg, sent, search)
    if job["type"] in ("delcampe_olympic", "delcampe_football"):
        from .delcampe_olympic import olympic_job
        return olympic_job(job, cfg, sent, search)
    if job["type"] == "delcampe_romania":
        from .delcampe_romania import romania_job
        return romania_job(job, cfg, sent, search)
    if job["type"] == "stickers":
        from .sticker_job import stickers_job
        return stickers_job(job, cfg, sent, search)
    problems, wanted, seen, extra = [], None, None, {}
    if job["type"] == "catalogue_wanted":
        job, wanted, problems, seen = wanted_job(job, job.get("seen", []))
    elif job["type"] == "newer":
        from .catalogue import load_countries
        from .newer import newer_job, newer_matches
        countries = load_countries()
        job, owned, problems, seen = newer_job(job, countries, job.get("seen", []))
    elif job["type"] == "sets":
        from .setlist import sets_job, sets_matches
        job, wanted, seen = sets_job(job, job.get("seen", []))
    elif job["type"] == "wantlist":
        job, search, wanted, seen, short = wantlist_job(job, search)
    found, errors, totals = collect(job, search, sent, cutoff)
    errors += problems
    if job["type"] == "theme":
        from .theme import theme_matches
        entries, matches = None, theme_matches(job, cfg, found)
    elif job["type"] == "catalogue_wanted":
        entries, matches = sum(len(v) for v in wanted.values()), wanted_matches(wanted, cfg, found)
    elif job["type"] == "newer":
        entries, matches = None, newer_matches(job, cfg, found, owned, countries)
    elif job["type"] == "sets":
        entries, matches = len(wanted), sets_matches(job, cfg, found, wanted)
    else:
        entries, matches = len(wanted), wantlist_matches(job, cfg, found, wanted)
        extra = {"note": wantlist_note(job, short)}
    log.info(f"  [{job['name']}] {len(found)} new listings checked, {len(matches)} match(es), "
             f"{len(errors)} error(s)")
    return {"entries": entries, "checked": len(found), "matches": matches, "errors": errors,
            "seen": seen, "totals": totals, "queries": [f"{q or '(all)'} in {c}" for _, c, q, _ in searches_of(job)], **extra}
