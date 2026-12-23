"""theme.py -- theme jobs (football, Olympic Games): no want list, cheap mint sets.

A listing is kept when ALL of these hold (words in config "theme_rules"):
  - mint: **, *, postfrisch, MNH, ungebraucht or mint; no used word and no "Falz" / MH / "mounted mint"
  - a set: Satz, kompl., Serie, Set, Block, "4v" / "4 Werte" (2 or more), or a Michel range or
    Block number in the title -- no single stamps
  - not a lot (Sammlung, Lot, Konvolut, Posten, Restposten, Partie, Album, Steckkarte)
  - not a sheet (Kleinbogen, Sheet of 5, ...); a title that also says Block / souvenir sheet is a block
  - no excluded country in the title (only jobs with "exclude_countries"; titles that name no
    country are kept)
  - a theme: the theme of the category it was found in, else a theme word in the title;
    when both themes apply, the first in "theme_order" (Olympics) wins
  - price in EUR (current bid for auctions) at or under the job's max price
Then the cheapest first: at most "per_theme" listings per theme, or "total" for the whole job.
"""

import re
from dataclasses import dataclass

from .matching import find_refs, used_re, word_re

_COUNT = re.compile(r"(?<![\w])(\d{1,2})\s?(?:v|w|werte|values|val)(?![^\W\d_])", re.I)


@dataclass(frozen=True)
class Rules:
    mint: object
    used: object
    lots: object
    sets: object
    sheets: object
    blocks: object
    countries: object
    themes: dict           # theme -> compiled words, in theme_order
    order: list


def compile_rules(cfg: dict) -> Rules:
    r = cfg["theme_rules"]
    return Rules(word_re(r["mint"]), used_re(r["used"]), word_re(r["lots"]), word_re(r["set_words"]),
                 word_re(r["sheets"]), word_re(r["blocks"]),
                 word_re(r["excluded_countries"]), {t: word_re(r["themes"][t]) for t in r["theme_order"]},
                 list(r["theme_order"]))


def is_set(title: str, rules: Rules) -> bool:
    if rules.sets.search(title):
        return True
    if any(int(m.group(1)) >= 2 for m in _COUNT.finditer(title)):
        return True
    return any(r.block or r.end > r.start for r in find_refs(title))


def is_sheet(title: str, rules: Rules) -> bool:
    """The owner collects sets and blocks, no sheets (jobs motifs, wanted, newer)."""
    return rules.sheets.search(title) is not None and rules.blocks.search(title) is None \
        and not any(r.block for r in find_refs(title))


def pick_theme(title: str, category_themes: set, rules: Rules):
    for t in rules.order:
        if t in category_themes or rules.themes[t].search(title):
            return t
    return None


def reject_reason(title: str, price, max_eur: float, rules: Rules, check_countries: bool):
    """None when the listing is acceptable, else why not (used by tests and the log)."""
    if price is None:
        return "no EUR price"
    if price > max_eur + 1e-9:
        return "too expensive"
    if rules.used.search(title):
        return "used / hinged / cover"
    if not rules.mint.search(title):
        return "no mint word"
    if rules.lots.search(title):
        return "lot / collection"
    if is_sheet(title, rules):
        return "sheet"
    if check_countries and rules.countries.search(title):
        return "excluded country"
    if not is_set(title, rules):
        return "not a set"
    return None


def theme_matches(job: dict, cfg: dict, found: dict) -> list:
    from .scanner import item_price, listing_row
    rules = compile_rules(cfg)
    keep = []
    for item, cat_themes in found.values():
        title, price = item.get("title", ""), item_price(item)
        theme = pick_theme(title, {t for t in cat_themes if t}, rules)
        if theme and reject_reason(title, price, job["max_eur"], rules, job.get("exclude_countries", False)) is None:
            keep.append(listing_row(item, price, [f"{theme} · mint set · max {job['max_eur']:.2f} €"], theme))
    keep.sort(key=lambda m: (m["price"], m["title"]))
    limit = job["limit"]
    if "per_theme" in limit:
        out = []
        for t in rules.order:
            out += [m for m in keep if m["theme"] == t][:limit["per_theme"]]
        return out
    return keep[:limit["total"]]

