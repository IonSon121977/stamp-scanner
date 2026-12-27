"""delcampe_olympic.py -- job "olympic_delcampe": the Olympic sets the owner does not have, on Delcampe. On request only.

Delcampe has one category for each Olympic Games. At "Run workflow" the owner gives (owner, 25 Dec 2026):
  years "1946-1960"   the sets of the list issued in these years, in the Games from 1 year before to 4 years after them:
                      these pages are read completely
  nothing             every set, all Games and "other & unclassified". What was read before is not read again: of each Games only
                      the offers added since the last search that covered all sets near these Games. New sets in the list
                      (or a new max price) were not covered: then the Games is read completely. Too long for one run
                      ("max_minutes"): what is done is remembered, the next run goes on
  a seller            delcampe_seller.py
READ_F remembers when each Games was read for which years. Matching: offers.py; the category of an offer (part of its link) tells
its Games, so two sets of a country from one year can be told apart when their title in the list names the city.
Job "football_delcampe" is the same with the categories of delcampe_football.py ("kind").
"""

import hashlib
import re
import sys
import time
from dataclasses import replace
from datetime import timedelta
from math import ceil

import requests

from .core import DOCS_DATA_DIR, ROOT, load_json, log, now_utc, parse_utc, save_json
from .delcampe import SITE, DelcampeError, _get, open_site, read_category
from .offers import TOLERANCE, cheapest, limit_of, rows_of
from .setlist import load_sets

READ_F = DOCS_DATA_DIR / "olympic_delcampe.json"
BEFORE, AFTER = 1, 4                       # a set of 1960 may be about the Games of 1959 ... 1964
OTHER = "other-unclassified"
WHAT, NOT_FOUND = "Olympic Games", "no Olympic Games"
_GAMES = re.compile(r"/olympic-games/((?:summer|winter)-(\d{4})-[a-z0-9\-]+|other-unclassified)/")
_NOT_A_CITY = {"city", "youth", "olympic", "games", "paralympic", "lake", "los", "de", "st"}
_CITIES = ("albertville amsterdam ampezzo antwerp athens atlanta barcelona beijing berlin calgary chamonix cortina garmisch grenoble helsinki innsbruck "
           "lausanne lillehammer london melbourne mexico milan montreal moritz moscow munich nagano nanjing oslo paris peking placid pyeongchang rio rome "
           "salt sapporo sarajevo seoul singapore sochi squaw stockholm sydney tokyo turin vancouver").split() + ["los angeles", "st. louis"]
_ALSO = {"torino": "turin", "morits": "moritz", "milano": "milan", "angeles": "los angeles", "beijing": "peking"}


def read_years(text: str) -> tuple:
    """"1946-1960" -> (1946, 1960), "1952" -> (1952, 1952), "" -> (0, 9999); None = not readable."""
    text = text.strip()
    if not text:
        return 0, 9999
    m = re.fullmatch(r"((?:18|19|20)\d\d)(?:\s*(?:-|–|/|to|bis)\s*((?:18|19|20)\d\d))?", text)
    years = (int(m[1]), int(m[2] or m[1])) if m else None
    return years if years and years[0] <= years[1] else None


def full_job(job: dict, cfg: dict) -> dict:
    """The job with the words of the job "wwf_delcampe" (words_from) and its own."""
    base = next(j for j in cfg["jobs"] if j["name"] == job["words_from"])
    words = {k: v for k, v in base.items() if k.endswith("_words")}
    words["exclude_words"] = words["exclude_words"] + job["more_exclude_words"]
    return {**words, **job}


def sets_of(job: dict, years: tuple) -> list:
    sets, _, _ = load_sets(job["nominal_share"], ROOT / job["list"], shop_shares=job["shop_shares"])
    top = job.get("email_max_eur")                               # football: never more, whatever the set is worth
    if top:
        sets = [replace(s, max_eur=min(s.max_eur, top)) if s.max_eur is not None else s for s in sets]
    return [s for s in sets if years[0] <= s.year <= years[1]]


def cities(slug: str) -> list:
    """"winter-1984-sarajevo" -> ["sarajevo"]; words that name the Games in the titles of the list."""
    words = [w for w in slug.split("-")[2:] if w not in _NOT_A_CITY and len(w) > 2]
    return words + [_ALSO[w] for w in words if w in _ALSO]


def _names(title: str, words) -> bool:
    return any(re.search(rf"\b{w}\b", title.lower()) for w in words)


def narrow_games(offer: dict, pool: list) -> list:
    """For offers.find: only sets that can be about the Games in whose category the offer is."""
    m = _GAMES.search(offer["url"])
    if not m or m[1] == OTHER:
        return pool
    season = m[1].split("-")[0]
    other = "winter" if season == "summer" else "summer"
    named = [s for s in pool if _names(s.title, cities(m[1]))]
    return named or [s for s in pool if not _names(s.title, _CITIES) and (other not in s.title.lower() or season in s.title.lower())]


def year_of(slug: str) -> int:
    return 0 if slug == OTHER else int(slug.split("-")[1])


def near(slug: str, sets: list) -> list:
    """The sets that are looked for in the category of these Games."""
    return [s for s in sets if s.year - BEFORE <= year_of(slug) <= s.year + AFTER]


def always(slug: str) -> bool:
    """Is this category read for every choice of years?"""
    return False


def path_of(job: dict, slug: str) -> str:
    return f"{job['category']}{slug}/"


def kind_for(job: dict):
    """The module with the categories of this job."""
    if job["type"] == "delcampe_football":
        from . import delcampe_football
        return delcampe_football
    return sys.modules[__name__]


def games_on(html: str) -> list:
    """All Games of the overview page, oldest first, "other & unclassified" last."""
    found = {m[1] for m in _GAMES.finditer(html)}
    return sorted(found, key=lambda g: (g == OTHER, year_of(g), g))


# -- what was read when ---------------------------------------------------------------------------
def key(s) -> str:
    """Changes when a row is another set or gets another max price."""
    return hashlib.sha256(f"{s.country}|{s.year}|{s.michel}|{s.imperf}|{s.max_eur}".encode()).hexdigest()[:8]


def last_read(memory: dict, slug: str, sets: list, near=near):
    """When were these Games last read for every set near them? None = not yet: read them completely."""
    spans, known = memory.get("games", {}).get(slug, []), memory.get("sets", {})
    close, times = near(slug, sets), []
    for s in close or sets:
        since = known.get(key(s))
        covered = [t for a, b, t in spans if a <= s.year <= b and since and since <= t]
        if not covered:
            return None
        times.append(max(covered))
    return parse_utc(min(times)) if times else None


def remember(memory: dict, done: list, years: tuple, sets: list, started: str) -> dict:
    """The memory after a run that has read the Games `done` for the sets of `years`."""
    known = memory.get("sets", {})
    games = {g: [list(x) for x in spans] for g, spans in memory.get("games", {}).items()}
    for g in done:
        games[g] = [x for x in games.get(g, []) if not (years[0] <= x[0] and x[1] <= years[1])] + [[*years, started]]
    return {"games": games, "sets": {k: known.get(k, started) for k in sorted({key(s) for s in sets})}}


# -- the job ---------------------------------------------------------------------------------------
def olympic_job(job: dict, cfg: dict, sent: dict, session=None) -> dict:
    """Result like scanner.scan_job; job["years"] = (from, to), job["again"] = read and e-mail everything again.
    "after_mail": called when the e-mail went out (or there was none): remembers what was read."""
    job, now, kind = full_job(job, cfg), job.get("now") or now_utc(), kind_for(job)
    years, everything = job["years"], job["years"] == (0, 9999)
    all_sets = sets_of(job, (0, 9999))
    sets = [s for s in all_sets if years[0] <= s.year <= years[1]]
    memory, s, begun = load_json(kind.READ_F, {}), session or requests.Session(), time.monotonic()
    offers, done, partly, error, late, games, cut = {}, [], 0, None, [], [], []
    try:
        opened = open_site(s)
        if not opened[0](job["category"]):
            raise DelcampeError("robots.txt no longer allows this category")
        time.sleep(job["pause_seconds"])
        games = kind.games_on(_get(s, SITE + job["category"]).text)
        if not games:
            raise DelcampeError(f"{kind.NOT_FOUND} on the overview page (Delcampe changed its pages)")
    except DelcampeError as e:
        error = f"Delcampe: {e}"
    chosen = games if everything else [g for g in games if sets and (kind.near(g, sets) or kind.always(g))]
    log.info(f"  [{job['name']}] {len(sets)} sets to look for, {len(chosen)} {kind.WHAT} to read")
    for i, g in enumerate(chosen):
        if time.monotonic() - begun > job["max_minutes"] * 60:
            late = chosen[i:]
            break
        since = last_read(memory, g, all_sets, kind.near) if everything and not job.get("again") else None
        days = ceil((now - since) / timedelta(days=1)) + 1 if since else 0
        top = max([job["unpriced_max_eur"]] + [limit_of(x, job) for x in kind.near(g, sets) or sets]) * TOLERANCE
        log.info(f"  [{job['name']}] {g}: " + (f"only offers of the last {days} days (read on {since:%d.%m.%Y})" if days else "all offers"))
        got = read_category(dict(job, category=kind.path_of(job, g), may_be_empty=True), top, s, days=days, opened=opened)
        offers.update(got["offers"])
        if got["error"]:
            error = f"{got['error']} ({g})"
            break
        if got["up_to"] is not None and got["up_to"] < top:       # Delcampe shows only the first 10,000 offers
            cut.append(f"{g} only up to {got['up_to']:.2f} €")
        partly += bool(days)
        done.append(g)
    best, why = cheapest(list(offers.values()), sets, job, cfg, now.year, narrow=kind.narrow_games)
    log.info(f"  [{job['name']}] {len(offers)} offers read; result: " + (", ".join(f"{n} {r}" for r, n in why.most_common()) or "nothing read"))
    name = "all years" if everything else f"{years[0]}-{years[1]}" if years[0] != years[1] else str(years[0])
    note = f"Sets of {name}. New offers among the {job['per_set']} cheapest complete ones of each set, and the cheapest one that does not say it is complete. Shipping is not included."
    if partly:
        note += f" {partly} {kind.WHAT} were searched before: only the offers added since then."
    if cut:
        note += f" NOT COMPLETE: {', '.join(cut)} could be read."
    if late:
        note += f" NOT FINISHED: {len(late)} {kind.WHAT} left. Start the job again, it goes on from here."
        log.info(f"  [{job['name']}] time is up, not read: {', '.join(late)}")
    return {"entries": len(sets), "checked": len(offers), "matches": rows_of(best, job, sent), "errors": [error] if error else [],
            "totals": {}, "queries": [], "note": note, "site": "delcampe.net", "label": f"{job['label']} ({name})",
            "online": [i for i in offers if i in sent],
            "after_mail": lambda: save_json(kind.READ_F, remember(memory, done, years, all_sets, now.isoformat(timespec="seconds")))}
