"""ebay_api.py -- official eBay Browse API: application token + keyword search, newest first.

No scraping of eBay pages (forbidden by eBay's User Agreement). Logs show HTTP status codes and
counts only -- never the keys, the token or a response body.
"""

import re
import time
from urllib.parse import quote

import requests

from .core import log, parse_utc

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
ITEM_URL = "https://api.ebay.com/buy/browse/v1/item/"
SCOPE = "https://api.ebay.com/oauth/api_scope"
ALL_OFFERS = "buyingOptions:{FIXED_PRICE|AUCTION|BEST_OFFER}"      # without it eBay leaves out auctions that have no fixed price
RETRY_STATUS = (429, 500, 502, 503, 504)


class EbayError(Exception):
    pass


def get_token(client_id: str, client_secret: str, session=None) -> str:
    if not client_id or not client_secret:
        raise EbayError("EBAY_CLIENT_ID / EBAY_CLIENT_SECRET missing (GitHub Secret)")
    s = session or requests.Session()
    try:
        r = s.post(TOKEN_URL, auth=(client_id, client_secret), timeout=30,
                   data={"grant_type": "client_credentials", "scope": SCOPE})
    except requests.RequestException as e:
        raise EbayError(f"token request failed: {type(e).__name__}") from None
    log.info(f"  eBay token: HTTP {r.status_code}")
    if r.status_code != 200:
        raise EbayError(f"token request failed: HTTP {r.status_code}{_error_code(r)}")
    token = (r.json() or {}).get("access_token")
    if not token:
        raise EbayError("token response has no access_token")
    return token


def _error_code(r) -> str:
    """eBay's short error code (e.g. "invalid_client") -- only that word, never the rest of the reply."""
    try:
        code = (r.json() or {}).get("error")
    except ValueError:
        return ""
    return f" ({code})" if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,40}", code) else ""


def _get(s, params: dict, headers: dict, tries: int = 2, url: str = SEARCH_URL):
    for attempt in range(1, tries + 1):
        try:
            r = s.get(url, params=params, headers=headers, timeout=30)
        except requests.RequestException as e:
            if attempt == tries:
                raise EbayError(f"search failed: {type(e).__name__}") from None
        else:
            if r.status_code == 200:
                return r
            if r.status_code not in RETRY_STATUS or attempt == tries:
                raise EbayError(f"search failed: HTTP {r.status_code}")
        time.sleep(3)


def _headers(token: str, cfg: dict) -> dict:
    headers = {"Authorization": f"Bearer {token}", "X-EBAY-C-MARKETPLACE-ID": cfg["marketplace"]}
    if cfg.get("deliver_to"):                                    # shipping cost to this country
        headers["X-EBAY-C-ENDUSERCTX"] = f"contextualLocation=country%3D{cfg['deliver_to']}"
    return headers


def get_description(token: str, item_id: str, cfg: dict, session=None) -> str:
    """The seller's description of one listing (HTML). "" when eBay does not give it."""
    r = _get(session or requests.Session(), {}, _headers(token, cfg), url=ITEM_URL + quote(item_id, safe=""))
    data = r.json() or {}
    return f"{data.get('shortDescription') or ''} \n {data.get('description') or ''}"


def get_seller(token: str, number: str, cfg: dict, session=None) -> str:
    """The eBay name of the seller of an offer (its number in the link). An offer with choices is a group of items."""
    s = session or requests.Session()
    try:
        data = _get(s, {"legacy_item_id": number}, _headers(token, cfg), url=ITEM_URL + "get_item_by_legacy_id").json() or {}
    except EbayError:
        data = _get(s, {"item_group_id": number}, _headers(token, cfg), url=ITEM_URL + "get_items_by_item_group").json() or {}
        data = (data.get("items") or [{}])[0]
    return (data.get("seller") or {}).get("username") or ""


def search_new(token: str, query: str, category: str, cfg: dict, cutoff=None, session=None,
               job: str = "") -> tuple:
    """Listings in `category` (with keywords `query`; "" = the whole category), newest first,
    until one was created before `cutoff` (or max_pages is reached).
    Returns (items, {"total": n, "pages": p})."""
    s = session or requests.Session()
    headers = _headers(token, cfg)
    params = {"sort": "newlyListed", "limit": cfg["page_limit"]}
    if category:
        params["category_ids"] = category
    if cfg.get("filter"):
        params["filter"] = cfg["filter"]
    if query:
        params["q"] = query
    items, pages, offset, total = [], 0, 0, 0
    while pages < cfg["max_pages"]:
        r = _get(s, dict(params, offset=offset), headers)
        pages += 1
        data = r.json() or {}
        total = data.get("total", 0) or 0
        batch = data.get("itemSummaries") or []
        older = False
        for it in batch:
            created = parse_utc(it.get("itemCreationDate"))
            if cutoff is not None and created is not None and created < cutoff:
                older = True
                break
            items.append(it)
        log.info(f"  [{job}] '{query}' in {category or 'all categories'} page {pages}: HTTP {r.status_code}, {len(batch)} listings "
                 f"(eBay total {total})")
        if older or not batch or not data.get("next"):
            break
        offset += len(batch)
    return items, {"total": total, "pages": pages}
