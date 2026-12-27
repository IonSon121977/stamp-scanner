"""football_titles.py -- what only football titles on Delcampe need (job "football_delcampe", used by offers.py and delcampe_football.py).

  season_end    "Juventus 2014/15" is the champion of 2015, not a collection of several years
  own_number    the number of a set of the list stands in the title, but the title does not say "Michel": "Ajman N°525/530 A"
  kind_of       World Cup, European Championship or Copa America: tells sets of one country and year apart
  names_fit     a set about a club or a person ("Juventus champion 2014/15") needs its name in the title
"""

import re
import unicodedata

from .setlist import version_ok

WORLD, EURO, AMERICA = "World Cup", "European Championship", "Copa America"
_SEASON = re.compile(r"(?<!\d)((?:19|20)\d\d)\s?[-–/]\s?((?:19|20)?\d\d)(?!\d)")
_CHAMPION = re.compile(r"(?<!\w)(?:champion\w*|campion[ei]?|campe[oó]n\w*|meister|scudetto|kampioen\w*)(?!\w)", re.I)
_CLUB_CHAMPION = re.compile(r"(?<!\w)(?:champions?|campion[ei]|campe[oó]n|scudetto|kampioen)(?!\w)", re.I)
_CATALOGUE = re.compile(r"(?<![^\W\d_])(?:yvert|y\s?[&.]?\s?t|yv|scott|sc|s\.?\s?g|sn|gibbons|unificato|sassone|edifil|cob|pa|bf|hb)(?![^\W\d_])", re.I)
_KINDS = ((WORLD, re.compile(r"(?<!\w)(?:world\s(?:(?:football|soccer)\s)?(?:cups?|champion\w*)|(?:fu(?:ß|ss)ball-?)?weltmeister\w*|wm|wk|wc|cmf|(?:coupes?|championnats?) du monde|"
                              r"mondia\w*|mundia\w*|copa (?:del? |do )?mundo|campionat\w (?:del )?mondo|jules rimet)(?!\w)", re.I)),
          (EURO, re.compile(r"(?<!\w)(?:european\s(?:(?:football|soccer)\s)?(?:cups?(?! winner)|champion\w*)|(?:fu(?:ß|ss)ball-?)?europameister\w*|em|ek|europei|europeo|eurocopa|"
                            r"(?:coupes?|championnats?) d.europe|(?<!\d\s)(?<!\d)euro\s?['’]?(?:19|20)?\d\d(?!\d))(?!\w)", re.I)),
          (AMERICA, re.compile(r"(?<!\w)(?:cop+a am[eé]rica|coupe d.am[eé]rique|(?:south )?american? cup)(?!\w)", re.I)))
_NO_NAME = set("football soccer club clubs years year anniversary champion champions championship cup first association federation italian french german world "
               "century amateur league legendary matches unites players winner balkan gulf gold serbia centre pools argentine calcio european star cricket".split())


def season_end(title: str) -> str:
    """"Italia 2015 Juventus campione 2014/15" -> "... 2015"."""
    def end(m):
        last = int(m[2]) if len(m[2]) == 4 else int(m[1][:2] + m[2])
        return str(last) if last == int(m[1]) + 1 else m[0]
    return _SEASON.sub(end, title) if _CHAMPION.search(title) else title


def _ends(a: str, b: str) -> str:
    """How 530 can be written after "525/": 530, 30."""
    return "|".join([b] + [b[-k:] for k in range(len(b) - 1, 0, -1) if a[:-k] + b[-k:] == b and len(a) == len(b)])


def own_number(title: str, s, imperf: bool) -> bool:
    """Has the title the number of this set, in the same version, and no other catalogue? One number alone needs a sign
    ("N° 1108 A", "#537") or its letter ("462A"); a number that can be a year never counts."""
    if len(s.ranges) != 1 or _CATALOGUE.search(title):
        return False
    a, b = s.ranges[0]
    if a >= 100000 or (not s.block and 1900 <= a <= 2030):
        return False
    letter, stop = r"(?:\s?([A-Z])(?![\w°º]))?(?!\w)", r"(?!\s?[-–/]\s?\d)"
    if s.block:
        rx = rf"(?<!\w)(?:(?:block|bloc|blok|blk|bl)[\s.]*(?:n[°ºr]\.?\s?)?|b(?=\d)){a}{letter}{stop}"
    elif b > a:
        rx = rf"(?<![\w.,/\-–])A?{a}\s?([A-Z])?\s?(?:-|–|/|à|al|to|bis)\s?(?:{_ends(str(a), str(b))}){letter}{stop}"
    else:
        rx = rf"(?<!\w)(?:n[°ºr]\.?|#)\s?{a}{letter}{stop}|(?<![\w.,/\-–]){a}([A-Z])(?!\w){stop}"
    return any(version_ok(s, next((g for g in reversed(m.groups()) if g), "").lower(), imperf) for m in re.finditer(rx, title, re.I))


def kind_of(title: str):
    """WORLD, EURO or AMERICA; "" = none of them, None = more than one."""
    found = [k for k, rx in _KINDS if rx.search(title)]
    return found[0] if len(found) == 1 else None if found else ""


def about_a_club(title: str) -> bool:
    """"AC Milan, Champion d'Italie": the champion of a country, not a cup."""
    return kind_of(title) == "" and _CLUB_CHAMPION.search(title) is not None


def _words(text: str) -> set:
    text = unicodedata.normalize("NFKD", text.lower())
    return set(re.findall(r"[a-z]+", "".join(c for c in text if not unicodedata.combining(c))))


def names_of(listed: str) -> set:
    """The words of a title of the list that name a club, person or place: "120 years Palermo football club" -> {"palermo"}."""
    return {w for w in _words(listed) if len(w) > 3 and w not in _NO_NAME}


def names_fit(listed: str, title: str) -> bool:
    """"FC Internazionale Milano" fits "Inter campione"; a set without a name in the list ("Football") fits always."""
    names = names_of(listed)
    return not names or any(t.startswith(n) or (len(t) > 4 and n.startswith(t)) for n in names for t in _words(title))
