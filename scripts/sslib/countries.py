"""countries.py -- the country of an eBay listing, from its title and the names of its eBay categories.

country_of            job olympic (config/olympic_countries.json): the first country of the title counts, a
                      title naming a country outside the list is never compared with it
country_of_worldwide  job football (config/football_countries.json on top): titles often name the host of the
                      World Cup ("Albanien WM Mexiko 1970"): a country named right after WM / EM / World Cup ...
                      or with only the year of the Cup ("Argentina 78") is the host, not the issuing country
                      job wwf: the same without hosts, config/wwf_countries.json on top of both files
                      job wwf_delcampe: as wwf, config/delcampe_countries.json (French, Italian ... names) on top
                      job football_delcampe: the names of wwf_delcampe, with hosts
"""

import re
from functools import lru_cache

from .core import ROOT, load_json
from .matching import word_re

NAMES_F = ROOT / "config" / "olympic_countries.json"
FOOTBALL_F = ROOT / "config" / "football_countries.json"
WWF_F = ROOT / "config" / "wwf_countries.json"
DELCAMPE_F = ROOT / "config" / "delcampe_countries.json"
OTHER = "(another country)"
_HOST_BEFORE = re.compile(
    r"(?<![^\W\d_])(?:\w*weltmeisterschaft\w*|\w*europameisterschaft\w*|WM|EM|World\s?Cup|Championships?|Euro|Coupe du Monde|"
    r"Mundial|Mondiali?|Copa (?:del )?Mundo|Championnats? du Monde|Campionat[oi] (?:del )?mondo)[\s,.:;/'’()\-]*(?:(?:of|soccer|(?:de |di )?football|fu(?:ß|ss)ball|(?:di )?calcio|(?:de )?f[uú]tbol)[\s,.\-]*)?(?:(?:\d{4}|\d{2})(?!\d)[\s,.:;/'’()\-]*)?(?:in\s+)?$", re.I)
_CO_HOSTS = [("japan|nippon", "korea"), ("belgi|belgique", "niederl|netherl|holland"), ("österreich|austria", "schweiz|switzerl"),
             ("polen|poland", "ukrain")]
_JOINED = re.compile(r"[\s,./&+\-–]*(?:(?:und|and|u\.)\s+)?", re.I)
_CUP_YEAR = re.compile(r"\s*['’´`]?\s?(?:62|66|70|74|78|82|86|90|94|98)(?!\d)(?!\s?[-–])")

_HOST_OF_YEAR = re.compile(r"(?:1966\s(?P<a>England)|(?:1974|2006)\s(?P<b>Germany|Deutschland|Allemagne)|1978\s(?P<c>Argentin\w+)|1982\s(?P<d>Spain|Spanien|Espagne)|"
                           r"1990\s(?P<e>Ital\w+)|1998\s(?P<f>France|Frankreich))\s(?:FIFA\s)?(?:World\s?Cup|WM|Coupe du Monde)(?![^\W\d_])", re.I)      # "1978 Argentina World Cup, Kenya"


@lru_cache(maxsize=None)
def _patterns(path):
    data = load_json(path, {})
    names = {}
    for country, words in data["names"].items():
        for w in words:
            names.setdefault(w, set()).add(country)
    start = {w: c for w, c in names.items() if w.startswith("^")}
    return ([(word_re([w]), c) for w, c in names.items() if w not in start]
            + [(re.compile(r"\s*" + word_re([w[1:]]).pattern, re.I), c) for w, c in start.items()],
            len(start), data["narrower"], word_re(data["other"]))


def countries_in(text: str) -> list:
    """[{countries}] named in the text, in order; a longer name wins over one inside it."""
    patterns, n_start, _, _ = _patterns(NAMES_F)
    spans = []
    for i, (rx, c) in enumerate(patterns):
        ms = [m for m in [rx.match(text)] if m] if i >= len(patterns) - n_start else rx.finditer(text)
        spans += [(m.start(), m.end(), c) for m in ms]
    keep = [s for s in spans if not any(o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)]
    return [c for _, _, c in sorted(keep, key=lambda s: s[0])]


def country_of(title: str, category_names: list, excluded) -> set:
    """Possible countries of a listing (more than one for "Russland": Russia or USSR); empty = not clear."""
    _, _, narrower, other = _patterns(NAMES_F)
    if excluded.search(title) or other.search(title):
        return set()
    named = countries_in(title)
    by_category = {c for name in category_names for found in countries_in(name) for c in found}
    pool = by_category
    if named:
        pool = set(named[0])
        for c in named[0]:                                       # "Deutschland ... DDR" -> DDR
            pool |= {n for s in named for n in s if n in narrower.get(c, [])}
        everything = set().union(*named)
        if by_category & everything and len(named) > 1:
            pool = by_category & everything
    return {c for c in pool if not (set(narrower.get(c, [])) & pool)}


@lru_cache(maxsize=None)
def _worldwide(files: tuple, excluded: str):
    """-> ([(regex, country)], narrower) with every known name; OTHER = countries outside the list."""
    parts = [load_json(f, {}) for f in files]
    names, narrower = {}, {}
    for data in parts:
        for country, words in data["names"].items():
            for w in words:
                names.setdefault(w.lstrip("^"), set()).add(country)
    patterns = [(word_re([w]), c) for w, c in names.items()]
    patterns += [(word_re([w]), {OTHER}) for data in parts for w in data["other"]]
    patterns.append((re.compile(excluded, re.I), {OTHER}))
    for data in parts:
        for country, inside in data["narrower"].items():
            narrower.setdefault(country, []).extend(inside)
    return patterns, narrower


def _spans(text: str, patterns: list) -> list:
    """[(start, end, {countries})] in order; a longer name wins over one inside it. Same place: OTHER comes last."""
    spans = [(m.start(), m.end(), c) for rx, c in patterns for m in rx.finditer(text)]
    keep = [s for s in spans if not any(o[0] <= s[0] and s[1] <= o[1] and o[1] - o[0] > s[1] - s[0] for o in spans)]
    return sorted(keep, key=lambda s: s[:2])


def _is_host(title: str, start: int, end: int) -> bool:
    known = _HOST_OF_YEAR.search(title)
    if known:                                                    # then the country behind "World Cup" is not the host
        return start == known.start(known.lastgroup)
    return _HOST_BEFORE.search(title[:start]) is not None or _CUP_YEAR.match(title, end) is not None


def _issuers(title: str, spans: list) -> list:
    """The spans that are not hosts; the second host counts too: "WM 2002 Japan / Südkorea Kroatien" -> Kroatien."""
    keep, host = [], None
    for a, b, c in spans:
        name = title[a:b]
        second = host and _JOINED.fullmatch(title[host[1]:a]) and any(
            re.search(x, title[host[0]:host[1]], re.I) and re.search(y, name, re.I) for p in _CO_HOSTS for x, y in (p, p[::-1]))
        host = (a, b) if second or _is_host(title, a, b) else None
        if not host:
            keep.append(c)
    return keep


def country_of_worldwide(title: str, category_names: list, excluded, wwf=False, delcampe=False, hosts=None) -> set:
    """Possible countries of a listing; empty = not clear or a country outside the list. hosts: titles name the host of a
    World Cup too (None = in every job but wwf)."""
    hosts = not wwf if hosts is None else hosts
    patterns, narrower = _worldwide((NAMES_F, FOOTBALL_F) + ((WWF_F,) if wwf else ()) + ((DELCAMPE_F,) if delcampe else ()),
                                    excluded.pattern)
    spans = _spans(title, patterns)
    issuers = _issuers(title, spans) if hosts else [c for _, _, c in spans]
    by_category = {c for name in category_names for _, _, found in _spans(name, patterns) for c in found} - {OTHER}
    named = issuers or ([] if by_category else [set().union(*(c for _, _, c in spans))])
    if not named:
        pool = set(by_category)
    else:
        pool = set(named[0])
        for s in named[1:]:                                      # "Aden ... Kathiri State" -> Kathiri
            pool = pool & s or pool
        for c in named[0]:                                       # "Ajman ... Manama" -> Manama
            pool |= {n for s in named for n in s if n in narrower.get(c, [])}
        everything = set().union(*named)
        if by_category & everything and len(named) > 1:
            pool = by_category & everything
    return {c for c in pool if not (set(narrower.get(c, [])) & pool)} - {OTHER}
