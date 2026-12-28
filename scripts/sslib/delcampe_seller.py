"""delcampe_seller.py -- on request: every set of the WWF, Olympic, football or Romania list that ONE Delcampe seller has (box "Only this seller").

Same matching as the jobs "wwf_delcampe", "olympic_delcampe" and "football_delcampe" (these two also with years) and the same rules for reading (delcampe.py). The lists of Delcampe do not say who sells
an offer, but the category can be filtered by the number of a member. That number is in the link of a member, else on the page
of an offer or shop: one page more to read. Offers over the max price are shown and marked, offers e-mailed before are shown
again. Nothing is saved: normal runs go on as before.
"""

import re
import time

import requests

from .core import ROOT, log, now_utc, vienna
from .delcampe import SITE, DelcampeError, _get, allowed, read_category
from . import delcampe_romania as romania
from .delcampe_olympic import full_job, kind_for, sets_of
from .html_email import matches_html
from .offers import OVER, cheapest, rows_of
from .setlist import load_sets
from .wantlist import load_csv

HELP = "Put the link of one of the seller's offers on Delcampe in the box."
SHOP = "/en_GB/collectables/store/"


def typed_seller(text: str) -> tuple:
    """-> (number of the member, page that tells it), one of them "". Typed: the link of an offer, shop or member, or the name."""
    text = text.strip()
    m = re.match(r"(?:https?://)?(?:www\.)?delcampe\.net(/[^?#\s]*)?(\?[^#\s]*)?", text, re.I)
    if not m:
        return "", SHOP + text if re.fullmatch(r"[\w.\-]{2,60}", text, re.ASCII) else ""
    path, query = m[1] or "", m[2] or ""
    number = re.search(r"/user/profile/(\d{1,12})(?!\d)", path) or re.search(r"seller_ids(?:%5B\d*%5D|\[\d*\])=(\d{1,12})(?!\d)", query, re.I)
    if number:
        return number[1], ""
    shop = re.search(r"/store/([\w.\-]{2,60})", path, re.ASCII)
    if shop:
        return "", SHOP + shop[1]
    return "", path if re.fullmatch(r"/[\w./%\-]+-\d+\.html", path, re.ASCII) else ""


def member_on(html: str) -> tuple:
    """-> (number, name) of the seller of an offer or shop page: the link "See the shop" or the filter box, then the name."""
    m = re.search(r'search\?seller_ids%5B0%5D=(\d+)"', html) or re.search(r'<input[^>]*name="seller_ids\[\]"[^>]*value="(\d+)"', html)
    name = re.search(rf'/user/profile/{m[1]}-([^"?&/]+)', html) if m else None
    return (m[1] if m else ""), (name[1] if name else "")


def summary(best: list, matches: list) -> str:
    total = sum(min(o["eur"] for _, o, _ in offers) for _, offers, _ in best)
    over = sum(OVER in m["hits"] for m in matches)
    return (f"{len(best)} different sets of your list, together {total:.2f} € without shipping (the cheapest offer of each)."
            + (f" {over} offer(s) over your max price, marked." if over else ""))


def delcampe_seller_run(typed: str, job: dict, cfg: dict, now, session, sender) -> int:
    number, page = typed_seller(typed)
    if not number and not page:
        log.error(f"SELLER: not a Delcampe name or link. {HELP}")
        return 2
    of_romania = job["type"] == "delcampe_romania"
    by_years, theme = job["type"] in ("delcampe_olympic", "delcampe_football"), job.get("theme_name", "WWF")
    job = full_job(job, cfg) if by_years else job
    s, name = session or requests.Session(), ""
    if page:
        try:
            if not allowed(s)(page):
                raise DelcampeError("robots.txt does not allow this page")
            time.sleep(job["pause_seconds"])
            number, name = member_on(_get(s, SITE + page).text)
        except DelcampeError as e:
            log.error(f"  [seller] {SITE + page}: {e}. {HELP}")
            return 1
        if not number:
            log.error(f"  [seller] no seller found on {SITE + page}. {HELP}")
            return 1
    name = name or f"member {number}"
    log.info(f"  [seller] ONLY the {theme} offers of \"{name}\" (member {number})")
    narrow = None
    if by_years:
        sets, narrow = sets_of(job, job["years"]), kind_for(job).narrow_games
    elif of_romania:
        sets = load_csv(ROOT / job["wantlist"])
    else:
        sets, _, _ = load_sets(job["nominal_share"], ROOT / job["list"], shop_shares=job["shop_shares"], price_share=job["price_share"], by_year=True)
    got = read_category(dict(job, name="seller", category=job.get("seller_category", job["category"])), float("inf"), s, number)
    every = dict(job, per_unsure=None, per_set=len(got["offers"]) or 1)
    best, why = romania.cheapest(list(got["offers"].values()), sets, every, cfg, now_utc().year, any_price=True) if of_romania else cheapest(list(got["offers"].values()), sets, every, cfg, now_utc().year, any_price=True, narrow=narrow)
    log.info(f"  [seller] {len(sets)} sets to look for; {len(got['offers'])} offers; result: "
             + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing found"))
    if got["error"]:
        log.error(f"  [seller] {got['error']}")
        if not got["offers"]:
            return 1
    matches = romania.rows_of(best, {}) if of_romania else rows_of(best, job, {})
    label = f"{theme} sets from {name} on Delcampe" + (f" ({job['years'][0]}-{job['years'][1]})" if by_years and job["years"][0] else "")
    note = summary(best, matches) + (" NOT COMPLETE: Delcampe stopped the reading, see the log." if got["error"] else "")
    html = matches_html(label, matches, vienna(now).strftime("%d.%m.%Y %H:%M"), note, "delcampe.net")
    return 0 if sender(f"[STAMPS] {label}: {len(matches)} offer(s)", html, cfg) and not got["error"] else 1
