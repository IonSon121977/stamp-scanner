"""sticker_seller.py -- on request: every sticker the owner misses that ONE eBay seller has (box "Only this seller").

Only the offers of this seller are read, with one search per album. Same matching as the daily job "stickers", on ebay.at and ebay.it, in all categories and wherever the seller is. Offers over
the price limit are shown and marked; offers e-mailed before are shown again. Nothing is saved: the daily run goes on as before.
"""

import re
from collections import Counter

from .core import log, vienna
from .ebay_api import EbayError, get_token
from .html_email import matches_html
from .offers import OVER
from .sticker_job import Ebay, collect, load_all, log_result, rows_of
from .stickers import read_title


HELP = "The name of a shop is often not the eBay name: put the link of one of the seller's offers (ebay.../itm/...) in the box."


def typed_seller(text: str, shops: dict) -> tuple:
    """-> (eBay name, number of an offer), one of them is "". Typed: a name, the link or number of one offer, the link of a
    shop. The name of a shop is often not the eBay name: `shops` (config/stickers.json) has an offer of the shops known so far."""
    text = text.strip()
    m = re.search(r"/itm/(?:[^/?#]+/)?(\d{9,15})(?!\d)", text) or re.fullmatch(r"(\d{9,15})", text)
    if m:
        return "", m[1]
    m = re.search(r"ebay\.[a-z.]+/(?:str|usr)/([^/?#\s]+)", text, re.I)
    name = m[1] if m else text
    if name.lower() in shops:
        return "", shops[name.lower()]
    return (name if re.fullmatch(r"[\w.*\-]{2,64}", name, re.ASCII) else ""), ""


def seller_of(number: str, sites: list, ebay) -> str:
    """The seller of an offer: asked on each site until one knows the offer."""
    for site in sites:
        try:
            name = ebay.seller(number, site)
        except EbayError:
            continue
        if name:
            return name
    return ""


def filter_works(name: str, job: dict, albums: dict, sites: list, ebay) -> bool:
    """eBay ignores a name it does not know and answers with everybody's offers: look at one page first."""
    for site in sites:
        for a in albums.values():
            try:
                items = ebay.search(a["queries"][0], site, dict(job, max_pages=1))[0]
            except EbayError:
                continue
            if items:
                return len(only_seller({i: (it, site) for i, it in enumerate(items)}, name)) == len(items)
    return True


def only_seller(found: dict, name: str) -> dict:
    """The offers of others are never used."""
    def seller(it): return ((it.get("seller") or {}).get("username") or "").lower()
    return {i: x for i, x in found.items() if seller(x[0]) == name.lower()}


def summary(matches: list, albums: dict, words, why: Counter) -> str:
    """How many different stickers, what they cost, what was left out."""
    cheapest = {}
    for m in matches:
        f = read_title(m["title"], albums, words)
        if not f.lot:
            cheapest[(f.album, f.numbers[0])] = min(m["price"], cheapest.get((f.album, f.numbers[0]), m["price"]))
    over = sum(OVER in m["hits"] for m in matches)
    note = f"{len(cheapest)} different single stickers you miss, together {sum(cheapest.values()):.2f} € without shipping (the cheapest offer of each)."
    if over:
        note += f" {over} offer(s) over your limit, marked."
    if why["choose your sticker"]:
        note += f" Not included: {why['choose your sticker']} \"choose your sticker\" offer(s)."
    return note


def seller_run(typed: str, job: dict, cfg: dict, env: dict, now, session, sender) -> int:
    rules, albums, words, problems = load_all(job)
    name, number = typed_seller(typed, rules["shops"])
    if not name and not number:
        log.error("SELLER: not an eBay name or a link to an offer or shop")
        return 2
    try:
        token = get_token(env.get("EBAY_CLIENT_ID", ""), env.get("EBAY_CLIENT_SECRET", ""), session)
    except EbayError as e:
        log.error(f"  [seller] {e}")
        return 1
    ebay, job = Ebay(token, None, cfg, session), dict(job, name="seller")
    if number:
        name = seller_of(number, rules["sites"], ebay)
        if not name:
            log.error(f"  [seller] eBay does not show the seller of offer {number} (ended?). {HELP}")
            return 1
    sites = [dict(s, seller=name, category_ids="", located_in=None) for s in rules["sites"]]
    in_shop = {a: dict(c, queries=[c["seller_query"]]) for a, c in rules["albums"].items()}         # one search per album is enough here
    if filter_works(name, job, in_shop, sites, ebay):
        log.info(f"  [seller] ONLY the offers of \"{name}\": {len(in_shop)} searches on each of {len(sites)} sites")
    elif not number:
        log.error(f"  [seller] eBay does not know the name \"{name}\". {HELP}")
        return 1
    else:                                                        # the name is sure: read as every day, use only this seller
        log.info(f"  [seller] eBay does not search by the name \"{name}\": all offers are read, only those of this seller are used")
        sites, in_shop = [dict(s, located_in=None) for s in rules["sites"]], rules["albums"]
    every, errors, _ = collect(job, dict(rules, sites=sites, albums=in_shop), ebay)
    found = only_seller(every, name)
    for e in errors + problems:
        log.error(f"  [seller] {e}")
    if not found:
        log.error(f"  [seller] no Panini offers of these albums from \"{name}\" on ebay.at or ebay.it.")
        return 1
    matches, why = rows_of("seller", found, {}, albums, rules, words, ebay, any_price=True)
    log_result("seller", albums, found, why)
    label = f"Panini stickers from {name}"
    note = summary(matches, albums, words, why) + (" NOT COMPLETE: some searches failed, see the log." if errors else "")
    html = matches_html(label, matches, vienna(now).strftime("%d.%m.%Y %H:%M"), note, " + ".join(s["label"] for s in sites))
    return 0 if sender(f"[STAMPS] {label}: {len(matches)} offer(s)", html, cfg) and not errors else 1
