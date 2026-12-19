"""scanner.py -- one job: search eBay, drop listings already e-mailed, match the rest.

Three kinds of job (config "type"):
  wantlist          -- match Michel numbers against the owner's list (matching.py)
  theme             -- mint sets of a theme, max price, cheapest first (theme.py)
  catalogue_wanted  -- the rows marked wanted in the owner's country lists (read only), searched
                       per country
"""

from .core import ROOT, log
from .ebay_api import EbayError
from .matching import Words, compile_words, match_listing, word_re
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
    """[(theme or None, category, query)] for every eBay call of the job."""
    out = []
    for s in job["searches"]:
        for q in s.get("queries") or [""]:
            out.append((s.get("theme"), s["category_ids"], q))
    return out


def collect(job: dict, search, sent: dict, cutoff=None) -> tuple:
    """-> ({item id: (item, {themes of the searches that found it})}, errors, totals).
    Listings already e-mailed are left out."""
    found, errors, totals = {}, [], {}
    for theme, category, q in searches_of(job):
        label = f"{q or '(all)'} in {category}"
        try:
            items, info = search(q, category, cutoff)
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


def wantlist_matches(job: dict, cfg: dict, found: dict) -> tuple:
    entries = load_csv(ROOT / job["wantlist"])
    words = compile_words(cfg)
    matches = []
    for item, _ in found.values():
        price = item_price(item)
        hits = match_listing(item.get("title", ""), price, entries, job["country_words"], words)
        if hits:
            matches.append(listing_row(item, price, [
                f"{e.michel} · {e.description} · max {e.max_eur:.2f} € · title: “{text}”" for e, text in hits]))
    return len(entries), matches


def theme_words(cfg: dict) -> Words:
    """Mint / used words of the theme jobs, with the Kleinbogen / Zf words of the want lists."""
    t, w = cfg["theme_rules"], cfg["words"]
    return Words(word_re(t["mint"]), word_re(t["used"]), word_re(w["kleinbogen"]), word_re(w["zf"]))


def wanted_job(job: dict) -> tuple:
    """-> (job with one search per country that has wanted rows, {country: [Entry]}, problems)."""
    from .catalogue import load_countries, wanted_entries
    countries = load_countries()
    entries, problems = wanted_entries(countries=countries)
    searches = [{"category_ids": job["category_ids"], "queries": [countries[k]["search"]]} for k in sorted(entries)]
    return dict(job, searches=searches), entries, problems


def wanted_matches(entries: dict, cfg: dict, found: dict) -> list:
    from .catalogue import compile_countries, country_of, load_countries
    countries = load_countries()
    compiled, words = compile_countries(countries), theme_words(cfg)
    matches = []
    for item, _ in found.values():
        title, price = item.get("title", ""), item_price(item)
        key = country_of(title, compiled)
        if key not in entries:
            continue
        names = [n.rstrip("*") for n in countries[key]["words"]]
        hits = match_listing(title, price, entries[key], names, words)
        if hits:
            matches.append(listing_row(item, price, [
                f"{countries[key]['label']} {e.michel} · {e.description} · max {e.max_eur:.2f} € · "
                f"title: “{text}”" for e, text in hits]))
    return matches


def scan_job(job: dict, cfg: dict, search, sent: dict, cutoff=None) -> dict:
    """search(query, category, cutoff) -> (items, info). Returns counts, matches and errors."""
    problems, wanted = [], None
    if job["type"] == "catalogue_wanted":
        job, wanted, problems = wanted_job(job)
    found, errors, totals = collect(job, search, sent, cutoff)
    errors += problems
    if job["type"] == "theme":
        from .theme import theme_matches
        entries, matches = None, theme_matches(job, cfg, found)
    elif job["type"] == "catalogue_wanted":
        entries, matches = sum(len(v) for v in wanted.values()), wanted_matches(wanted, cfg, found)
    else:
        entries, matches = wantlist_matches(job, cfg, found)
    log.info(f"  [{job['name']}] {len(found)} new listings checked, {len(matches)} match(es), "
             f"{len(errors)} error(s)")
    return {"entries": entries, "checked": len(found), "matches": matches, "errors": errors,
            "totals": totals, "queries": [f"{q or '(all)'} in {c}" for _, c, q in searches_of(job)]}
