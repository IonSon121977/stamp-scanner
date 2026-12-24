"""sticker_seller.py -- on request: every sticker the owner misses that ONE eBay seller has (box "Only this seller").

Same matching as the daily job "stickers", on ebay.at and ebay.it, in all categories and wherever the seller is. Offers over
the price limit are shown and marked; offers e-mailed before are shown again. Nothing is saved: the daily run goes on as before.
"""

import re
from collections import Counter

from .core import log, vienna
from .ebay_api import EbayError, get_token
from .html_email import matches_html
from .sticker_job import OVER, Ebay, collect, load_all, log_result, rows_of
from .stickers import read_title


def seller_name(text: str) -> str:
    """The name from what was typed: "Name", "https://www.ebay.it/str/name?..." or ".../usr/name". "" = not usable."""
    text = text.strip()
    m = re.search(r"ebay\.[a-z.]+/(?:str|usr)/([^/?#\s]+)", text, re.I)
    name = (m[1] if m else text).lower()
    return name if re.fullmatch(r"[\w.*\-]{2,64}", name, re.ASCII) else ""


def only_seller(found: dict, name: str) -> dict:
    """If eBay does not know the name it may answer with the offers of everybody: these are never used."""
    def seller(it): return ((it.get("seller") or {}).get("username") or "").lower()
    return {i: x for i, x in found.items() if seller(x[0]) == name}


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
    name = seller_name(typed)
    if not name:
        log.error("SELLER: not an eBay name or a link to a shop")
        return 2
    try:
        token = get_token(env.get("EBAY_CLIENT_ID", ""), env.get("EBAY_CLIENT_SECRET", ""), session)
    except EbayError as e:
        log.error(f"  [seller] {e}")
        return 1
    rules, albums, words, problems = load_all(job)
    sites = [dict(s, seller=name, category_ids="", located_in=None) for s in rules["sites"]]
    ebay = Ebay(token, None, cfg, session)
    every, errors, _ = collect(dict(job, name="seller"), dict(rules, sites=sites), ebay)
    found = only_seller(every, name)
    for e in errors + problems:
        log.error(f"  [seller] {e}")
    if not found:
        log.error(f"  [seller] no Panini offers of these albums from \"{name}\" on ebay.at or ebay.it. The name of a shop can differ from the "
                  "eBay name: use the name shown beside the feedback number on one of the seller's offers.")
        return 1
    matches, why = rows_of("seller", found, {}, albums, rules, words, ebay, any_price=True)
    log_result("seller", albums, found, why)
    label = f"Panini stickers from {name}"
    note = summary(matches, albums, words, why) + (" NOT COMPLETE: some searches failed, see the log." if errors else "")
    html = matches_html(label, matches, vienna(now).strftime("%d.%m.%Y %H:%M"), note, " + ".join(s["label"] for s in sites))
    return 0 if sender(f"[STAMPS] {label}: {len(matches)} offer(s)", html, cfg) and not errors else 1
