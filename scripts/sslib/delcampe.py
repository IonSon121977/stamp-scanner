"""delcampe.py -- reads one public category of delcampe.net, page by page (job "wwf_delcampe").

Delcampe has no public API to search the offers of others, so this reads the category pages every visitor sees.
The rules, agreed with the owner on 23 Dec 2026 -- keep them:
  - only the categories in config/scanner.json, never a page robots.txt forbids (like the general search). robots.txt is read
    at the start of every run; when it no longer allows the category, nothing is read
  - the cheapest offers first ("Least expensive first" of the site), and stop above the owner's highest max price: fewer
    pages, and what a stopped run misses is dearer than what it read. Delcampe shows the first 10,000 offers of a list
  - once a day (or when the owner starts it), one page at a time, "pause_seconds" between two pages, no login, our own honest name (USER_AGENT)
  - HTTP 401 / 403 / 429, a page without offers or a redirect elsewhere = we are not wanted: stop at once,
    no second try, no way around it. Only a network error or HTTP 5xx is tried once more
Prices are shown in the currency Delcampe picks for the visitor's country (dollars in the USA, where GitHub's servers
are); they are converted with the day's reference rates of the European Central Bank.
"""

import re
import time
from html import unescape
from urllib.robotparser import RobotFileParser

import requests

from .core import log

SITE = "https://www.delcampe.net"
RATES_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
USER_AGENT = "stamp-scanner/1.0 (personal want list check; once a day)"
CURRENCIES = {"€": "EUR", "EUR": "EUR", "US$": "USD", "USD": "USD", "£": "GBP", "GBP": "GBP", "CHF": "CHF"}
SHOWN = 10000                                                    # offers of a list Delcampe shows at most
_ITEM = re.compile(r'(?=<div id="item-\d+" data-watch-item)')
_LINK = re.compile(r'<a\s[^>]*?href="([^"]+-(\d+)\.html)"\s+title="([^"]*)"\s+class="item-link"')
_PRICE = re.compile(r'class="item-price[^"]*">([^<]+)<')
_AUCTION = re.compile(r'class="selling-type-icon bid"')
_PAGE = re.compile(r'[?&;]page=(\d+)[^"]*" class="pag-number')
_RATE = re.compile(r"currency='([A-Z]{3})'\s+rate='([\d.]+)'")
_AMOUNT = re.compile(r"^(?:±\s*)?(\D*?)\s*(\d[\d,]*(?:\.\d+)?)\s*(\D*)$")


class DelcampeError(Exception):
    pass


def _get(s, url: str, params=None):
    for attempt in (1, 2):
        try:
            r = s.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=40)
        except requests.RequestException as e:
            problem = type(e).__name__
        else:
            if r.status_code == 200:
                return r
            problem = f"HTTP {r.status_code}"
            if r.status_code < 500:                              # 403, 429 ...: not wanted, no second try
                break
        if attempt == 1:
            time.sleep(60)
    raise DelcampeError(problem)


def load_rates(s) -> dict:
    """{currency: how much of it is 1 EUR}."""
    try:
        rates = {c: float(v) for c, v in _RATE.findall(_get(s, RATES_URL).text)}
    except DelcampeError as e:
        raise DelcampeError(f"no exchange rates from the European Central Bank ({e})") from None
    if "USD" not in rates:
        raise DelcampeError("no exchange rates from the European Central Bank (page not readable)")
    return dict(rates, EUR=1.0)


def price_eur(text: str, rates: dict):
    """"± US$26.22" -> 24.56; None when the currency or the number is not clear."""
    m = _AMOUNT.match(text.replace("\xa0", " ").strip())
    currency = CURRENCIES.get((m[1] or m[3]).strip()) if m and not (m[1].strip() and m[3].strip()) else None
    return round(float(m[2].replace(",", "")) / rates[currency], 2) if currency in rates else None


def read_page(html: str, rates: dict) -> list:
    """The offers of one category page: [{id, title, url, shown, eur, auction}]."""
    offers = []
    for part in _ITEM.split(html)[1:]:
        link, price = _LINK.search(part), _PRICE.search(part)
        if link and price:
            shown = " ".join(unescape(price[1]).replace("±", "").split())
            offers.append({"id": link[2], "title": " ".join(unescape(link[3]).split()), "url": SITE + unescape(link[1]),
                           "shown": shown, "eur": price_eur(shown, rates), "auction": _AUCTION.search(part) is not None})
    return offers


def allowed(s):
    """-> function: does robots.txt allow this path to us? It is read again in every run."""
    robots = RobotFileParser()
    robots.parse(_get(s, SITE + "/robots.txt").text.splitlines())
    return lambda path: robots.can_fetch(USER_AGENT, SITE + path)


def open_site(s) -> tuple:
    """-> (function: is this path allowed, exchange rates). Several categories in one run: opened once."""
    return allowed(s), load_rates(s)


def _filter(html: str, seller: str, days: int) -> bool:
    """Does the page say that it is filtered as asked? (else it would be everybody's or all offers)"""
    return (not seller or re.search(rf'<input[^>]*name="seller_ids\[\]"[^>]*value="{seller}"', html) is not None) \
        and (not days or re.search(rf'<input[^>]*name="started_days"[^>]*value="{days}"', html) is not None)


def read_category(job: dict, limit: float, session=None, seller: str = "", days: int = 0, opened: tuple = None) -> dict:
    """Every offer up to `limit` EUR; `seller`: the number of a member, only the offers of this one; `days`: only offers
    added in the last days (both are filters of the site). `opened`: result of open_site. -> {"offers": {id: offer}, "read": pages read, "up_to": None = complete, else the
    price of the dearest offer read, "error": why it stopped or None}."""
    s, path = session or requests.Session(), job["category"]
    offers, page, last, error, dearest, done = {}, 0, 1, None, 0.0, False
    try:
        can_read, rates = opened or (allowed(s), None)
        if not can_read(path):
            raise DelcampeError("robots.txt no longer allows this category")
        rates = rates or load_rates(s)
        while not done and page < min(last, SHOWN // job["page_size"]):
            time.sleep(job["pause_seconds"])
            only = {**({"seller_ids[]": seller} if seller else {}),
                    **({"started_days": days, "duration_selection": "started_hours"} if days else {})}
            r = _get(s, SITE + path, {"order": "price_asc", "size": job["page_size"], "page": page + 1, **only})
            found = read_page(r.text, rates)
            if not _filter(r.text, seller, days):
                raise DelcampeError(f"the page is not only from this {'seller' if seller else 'time'} (Delcampe changed its pages)")
            if (seller or days or job.get("may_be_empty")) and not found and not page and "no items matching your search" in r.text:
                done = True
                break
            if not found or path not in r.url:
                raise DelcampeError("a page without offers (blocked, or Delcampe changed its pages)")
            if all(o["eur"] is None for o in found):
                raise DelcampeError(f"prices not readable: {found[0]['shown'][:20]}")
            page += 1
            last = max([page] + [int(n) for n in _PAGE.findall(r.text)])
            offers.update((o["id"], o) for o in found)
            prices = [o["eur"] for o in found if o["eur"] is not None]
            dearest, done = max(dearest, *prices), page == last or min(prices) > limit
            if page % 10 == 0 or done:
                log.info(f"  [{job['name']}] page {page} of {last}: {len(offers)} offers, up to {dearest:.2f} EUR")
    except DelcampeError as e:
        error = f"Delcampe: {e}; {page} page(s) read"
    return {"offers": offers, "read": page, "up_to": None if done else dearest, "error": error}
