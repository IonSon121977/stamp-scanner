"""delcampe_football.py -- job "football_delcampe": the football sets the owner does not have, on Delcampe. On request only.

The same job as "olympic_delcampe" (delcampe_olympic.py: years, everything new, one seller, what was read when), with other categories:
  - one category for each World Cup: read when it is 1 year before to 4 years after the year of issue
  - European Championship, clubs, unused stamps, unclassified ...: no year in the category, so read in every run
  - "Used stamps" and "Covers & Documents" are never read
Matching: offers.py with football_titles.py. An offer that costs more than "email_max_eur" is never e-mailed.
"""

import re

from .core import DOCS_DATA_DIR
from .delcampe_olympic import AFTER, BEFORE
from .football_titles import AMERICA, EURO, WORLD, about_a_club, kind_of, names_fit, names_of

READ_F = DOCS_DATA_DIR / "football_delcampe.json"
STAMPS = "/en_GB/collectables/stamps/"
WHAT, NOT_FOUND = "football categories", "no football categories"
_CATEGORY = re.compile(rf'"(?:https://www\.delcampe\.net)?{STAMPS}(soccer(?:-world-cup)?/[a-z0-9\-/]+)/"')
_CUP = re.compile(r"soccer(?:-world-cup|/world-cup)/(\d{4})-")
_NEVER = ("soccer/used-stamps", "soccer/soccer-theme/covers-documents")
_KIND = (("/soccer-world-cup/", WORLD), ("/soccer/world-cup/", WORLD), ("/soccer/uefa-european-championship/", EURO),
         ("/soccer/soccer-american-cup/", AMERICA), ("/soccer/famous-clubs/", "clubs"))


def year_of(slug: str) -> int:
    m = _CUP.match(slug)
    return int(m[1]) if m else 0


def always(slug: str) -> bool:
    return not year_of(slug)


def near(slug: str, sets: list) -> list:
    """The sets that are looked for in the category of this World Cup; [] for a category without a year (= all sets)."""
    return [s for s in sets if s.year - BEFORE <= year_of(slug) <= s.year + AFTER]


def games_on(html: str) -> list:
    """All categories with offers, World Cups first, oldest first."""
    found = {m[1] for m in _CATEGORY.finditer(html)}
    found = {c for c in found if c not in _NEVER and not any(o.startswith(c + "/") for o in found)}      # not "Soccer theme" itself
    return sorted(found, key=lambda c: (always(c), year_of(c), c))


def path_of(job: dict, slug: str) -> str:
    return f"{STAMPS}{slug}/"


def narrow_games(offer: dict, pool: list) -> list:
    """For offers.find: only sets that can be meant. What the title says counts more than the category."""
    kind = kind_of(offer["title"])
    if about_a_club(offer["title"]):
        kind = "clubs"
    elif kind == "":
        kind = next((k for part, k in _KIND if part in offer["url"]), "")
    pool = [s for s in pool if kind_of(s.title) or names_fit(s.title, offer["title"])]
    named = [s for s in pool if not kind_of(s.title) and names_of(s.title)]                     # Juventus, and the title says Juventus
    if kind == "clubs":
        return named or [s for s in pool if not kind_of(s.title)]
    if kind:                                                     # never "150 years FA Cup" for a World Cup offer
        return [s for s in pool if kind_of(s.title) == kind] or named
    return named if named and kind == "" else pool
