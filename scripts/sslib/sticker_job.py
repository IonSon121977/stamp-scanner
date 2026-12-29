"""sticker_job.py -- job "stickers": missing Panini stickers on ebay.at and ebay.it (settings: config/stickers.json).

Every run looks at all offers online, so a price that went down is seen too; what was e-mailed before stays out, and the
same offer on both sites is used once. Which stickers a title offers: stickers.py. Price limits (owner, 24 Dec 2026):
  one sticker             max_price of the row; else the player's own price ("player_max_eur"), badge 10, important player 7,
                          else 4.99 / 3 / 2.50 EUR by album
  lot, numbers known      price divided by the stickers the owner still misses: 4 / 2.50 / 2.50 EUR
  lot, numbers not known  price divided by the quantity in the title: 2 / 1.90 / 1.20 EUR, "check the photo"
Albums and the lots of Euro 88, Euro 92 and USA 94: sticker_more.py.
Numbers of a lot that are not in the title are looked for in the description. Shipping is shown, not counted.
"""

from collections import Counter

from .core import ROOT, load_json, log
from .ebay_api import ALL_OFFERS, EbayError, get_description, get_seller, search_new
from .offers import OVER
from .scanner import buying_label, item_price
from .sticker_more import More
from .stickers import Rules, load_stickers, numbers_in_description, read_title

ONLY_NUMBER = "Only a number in the title, no name: check the photo"
CHECK = "Lots: numbers not known, check the photo"


class Ebay:
    """The two eBay calls of this job, for any of its sites."""
    def __init__(self, token, token_error, cfg: dict, session=None):
        self.token, self.token_error, self.cfg, self.session = token, token_error, cfg, session

    def _site(self, site: dict) -> dict:
        parts = [ALL_OFFERS]
        if site.get("seller"):
            parts.append(f"sellers:{{{site['seller']}}}")
        if site.get("located_in"):
            parts.append(f"itemLocationCountry:{site['located_in']}")
        return dict(self.cfg, marketplace=site["marketplace"], deliver_to=site.get("deliver_to"), filter=",".join(parts))

    def search(self, query: str, site: dict, job: dict) -> tuple:
        if self.token_error:
            raise EbayError(self.token_error)
        cfg = dict(self._site(site), max_pages=job["max_pages"])
        return search_new(self.token, query, site["category_ids"], cfg, None, self.session, f"{job['name']} {site['label']}")

    def seller(self, number: str, site: dict) -> str:
        return get_seller(self.token, number, self._site(site), self.session)

    def description(self, item_id: str, site: dict) -> str:
        return get_description(self.token, item_id, self._site(site), self.session)


def collect(job: dict, rules: dict, ebay) -> tuple:
    """-> ({item id: (item, site)}, errors, totals). The first site that has an offer counts."""
    found, errors, totals = {}, [], {}
    for site in rules["sites"]:
        for album in rules["albums"].values():
            for q in album["queries"]:
                label = f"{q} on {site['label']}"
                try:
                    items, info = ebay.search(q, site, job)
                except EbayError as e:
                    errors.append(f"search {label}: {e}")
                    continue
                totals[label] = info.get("total", 0)
                for it in items:
                    if it.get("itemId"):
                        found.setdefault(it["itemId"], (it, site))
    return found, errors, totals


def shipping_text(item: dict) -> str:
    cost = ((item.get("shippingOptions") or [{}])[0].get("shippingCost") or {})
    try:
        value = float(cost["value"])
    except (KeyError, TypeError, ValueError):
        return "shipping: see the offer"
    return f"shipping {value:.2f} {cost.get('currency', '')}".rstrip() if value else "free shipping"


def limit_of(s, rules: dict) -> tuple:
    """-> (max price of one sticker, why)."""
    if s.max_eur is not None:
        return s.max_eur, "your max price"
    player = rules["player_max_eur"].get(s.album, {}).get(str(s.number))
    if player is not None:
        return player, "your price for this player"
    if s.type == "Badge":
        return rules["badge_max_eur"], "badge"
    if s.important:
        return rules["important_max_eur"], "important player"
    return rules["albums"][s.album]["single_max_eur"], ""


def sticker_name(s) -> str:
    return " · ".join(x for x in (f"no. {s.number}", s.name if s.type != "Badge" else "Badge", s.team) if x)


def _lot(f, price: float, stickers: dict, rules: dict, any_price: bool = False) -> tuple:
    """-> (section, lines of the e-mail) or (None, why not)."""
    if f.numbers:
        need = [stickers[n] for n in f.numbers if n in stickers and stickers[n].wanted]
        top = rules["albums"][f.album]["lot_max_eur"]
        if not need:
            return None, "lot: you have them all"
        over = price / len(need) > top + 1e-9
        if over and not any_price:
            return None, "lot: too expensive"
        return f"{f.album}: lots", [f"{len(need)} of {len(f.numbers)} you miss: {', '.join(str(s.number) for s in need)}",
                                    f"{price / len(need):.2f} € per sticker you miss · max {top:.2f} € · {f.how}"] + [OVER] * over
    if not f.quantity:
        return None, "lot: no numbers and no quantity"
    top = rules["albums"][f.album]["unknown_lot_max_eur"]
    if price / f.quantity > top + 1e-9:
        return None, "lot: numbers not known, too expensive"
    lines = [f"{f.album} · {f.quantity} stickers · {price / f.quantity:.2f} € each · max {top:.2f} €"]
    if len(f.teams) == 1:
        miss = [s.number for s in stickers.values() if s.wanted and s.team == f.teams[0]]
        if not miss:
            return None, "lot: you have them all"
        lines.append(f"you miss from {f.teams[0]}: {', '.join(map(str, miss))}")
    return CHECK, lines


def match(title: str, price: float, albums: dict, rules: dict, words: Rules, describe=None, any_price: bool = False) -> tuple:
    """-> (section, place in it, lines) or (None, 0, why not). describe() -> description of the listing.
    any_price: too expensive ones too, marked (only one seller, sticker_seller.py)."""
    f = read_title(title, albums, words)
    if f.left_out:
        return None, 0, f.left_out
    stickers = albums[f.album]
    if f.lot:
        top = rules["albums"][f.album]["lot_max_eur"]
        if not f.numbers and describe and (any_price or price / (f.quantity or words.sizes[f.album]) <= top):
            numbers = numbers_in_description(describe(), f, albums, words)
            if numbers:
                f = type(f)(**{**f.__dict__, "numbers": numbers, "how": "numbers from the description: check them"})
        section, lines = _lot(f, price, stickers, rules, any_price)
        place = price / (f.quantity or 1)
    else:
        s = stickers[f.numbers[0]]
        top, why = limit_of(s, rules)
        if not s.wanted:
            return None, 0, "you have it"
        over = price > top + 1e-9
        if over and not any_price:
            return None, 0, "too expensive"
        section, place = ONLY_NUMBER if f.how == "number only" else s.album, s.number
        lines = [(f"{s.album} · " if section == ONLY_NUMBER else "") + sticker_name(s) + (f" · {why}" if why else "") + f" · max {top:.2f} €", f"found by {f.how}"] + [OVER] * over
    if section is None:
        return None, 0, lines
    return section, place, lines + ([] if f.back else ["BACK UNCLEAR: the title does not say that the back is still there"])


def load_all(job: dict) -> tuple:
    """-> (settings, {album: {number: Sticker}}, words, problems of the list)."""
    rules = load_json(ROOT / job["rules"], None)
    albums, problems = load_stickers(ROOT / job["list"])
    unknown = sorted(set(albums) - set(rules["albums"]))
    return rules, {a: s for a, s in albums.items() if a not in unknown}, Rules(rules), \
        problems + [f"sticker list: unknown album {a}" for a in unknown]


def rows_of(name: str, found: dict, sent: dict, albums: dict, rules: dict, words: Rules, ebay, any_price: bool = False, more: More = None) -> tuple:
    """-> (rows of the e-mail in its order, Counter of the reasons)."""
    why, matches, left = Counter(), [], [rules["max_descriptions"]]
    examples = {reason: [] for reason in rules["log_titles_of"]}
    order = [x for a in rules["albums"] for x in (a, f"{a}: lots")] + [ONLY_NUMBER, CHECK] + (more.sections() if more else [])
    for iid, (item, site) in found.items():
        if iid in sent:
            why["e-mailed before"] += 1
            continue
        price = item_price(item)
        if price is None:
            why["no price in EUR"] += 1
            continue
        if item.get("itemGroupHref") or item.get("itemGroupType"):
            why["choose your sticker"] += 1
            continue

        def describe():
            if left[0] <= 0:
                why["(description not read: limit)"] += 1
                return ""
            left[0] -= 1
            try:
                return ebay.description(iid, site)
            except EbayError:
                why["(description not readable)"] += 1
                return ""
        section, place, lines = more and more.match(item.get("title", ""), price) or match(item.get("title", ""), price, albums, rules, words, describe, any_price)
        why["match" if section else lines] += 1
        if not section and len(examples.get(lines, [None] * 40)) < 40:
            examples[lines].append(item.get("title", ""))
        if section:
            country = (item.get("itemLocation") or {}).get("country")
            lines.append(" · ".join(x for x in (shipping_text(item), f"from {country}" if country else "", site["label"]) if x))
            matches.append((order.index(section), place, price, {
                "item_id": iid, "title": item.get("title", ""), "price": price, "theme": section, "url": item.get("itemWebUrl", ""),
                "buying": buying_label(item), "end": item.get("itemEndDate", ""), "hits": lines}))
    for reason, titles in examples.items():                      # to see whether the rules are too strict
        for t in titles:
            log.info(f"  [{name}] {reason}: {t[:120]}")
    matches.sort(key=lambda m: m[:3])
    return [m[3] for m in matches], why


def log_result(name: str, albums: dict, found: dict, why: Counter) -> int:
    """-> how many stickers are looked for."""
    wanted = sum(s.wanted for a in albums.values() for s in a.values())
    log.info(f"  [{name}] {wanted} stickers to look for; {len(found)} offers online; result: "
             + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing found"))
    return wanted


def stickers_job(job: dict, cfg: dict, sent: dict, ebay) -> dict:
    """Result like scanner.scan_job; "online" = offers e-mailed earlier that are still there (they stay remembered)."""
    rules, albums, words, problems = load_all(job)
    found, errors, totals = collect(job, rules, ebay)
    more = More(rules, albums, words)
    for settings in more.searches(rules):
        also, failed, counts = collect(job, settings, ebay)
        found.update((i, x) for i, x in also.items() if i not in found)
        errors, totals = errors + failed, {**counts, **totals}
    matches, why = rows_of(job["name"], found, sent, albums, rules, words, ebay, more=more)
    wanted = log_result(job["name"], albums, found, why)
    return {"entries": wanted, "checked": len(found), "matches": matches, "errors": errors + problems, "totals": totals,
            "queries": list(totals), "site": " + ".join(s["label"] for s in rules["sites"]), "online": [i for i in found if i in sent],
            "note": "New offers only. Shipping is not counted in the prices. For an auction it is the price now."}
