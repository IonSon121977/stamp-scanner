"""stickers.py -- which Panini stickers does an eBay title offer? (job "stickers", list data/stickers/panini.csv)

The list has every sticker of the three albums, also those the owner has: so a lot can be compared with it, and a name
that belongs to another sticker is noticed. The rules (owner, 24 Dec 2026):
  - "Panini" and exactly one of the albums (a name of it with its year: "Mexico 86", "WM 1986", "World Cup 86")
  - no "choose your sticker" offer, no album / packet / reprint / other brand (words in config/stickers.json)
  - unused, with its back; a title that does not say so is shown as "back unclear"
  - one sticker: by its number; a name, country or "badge" in the title must fit that number. No number: by the name,
    or by badge + country
  - more than one sticker: a lot, with the numbers in it when the title has them, else only the quantity
"""

import csv
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .catalogue import _num
from .matching import word_re

COLUMNS = ["wanted", "album", "number", "type", "team", "name", "important", "max_price"]
YES = {"yes", "y", "ja", "x", "1"}
SHIRT = 23                    # an unmarked number up to this beside a player's name is read as the shirt number
_MARK = r"(?<![a-z])(?:nr|no|n|num|numero|nummer|number|sticker|figurina|fig)(?![a-z])[\s.:°º#]*|#\s*"
_SEP = r"(?:\s*(?:[,;+&/]|-|–|(?<![a-z])(?:und|and|e|y)(?![a-z]))\s*|\s+)"
_MARKED = re.compile(rf"(?:{_MARK})(\d{{1,3}}(?!\d)(?:{_SEP}\d{{1,3}}(?!\d))*)")
_NUMBER = re.compile(r"(?<![\d.,])\d{1,3}(?!\d)")
_RANGE = re.compile(r"(?<!\d)(\d{1,3})\s*(?:-|–|/|bis|al|to)\s*(\d{1,3})(?!\d)")
_FILL = r"(?:(?:verschiedene\w*|versch\.?|different|diverse|diversi|differenti|circa|ca\.?|panini|original\w*|lose|loose|;)\s+)*"
_QUANTITY = re.compile(rf"(?<!\d)(\d{{1,3}})\s*(?:x\s*)?{_FILL}(?:stickers|stickern|figurine|figus|sammelbilder|bilder|stk|pezzi|pz|pcs|pieces|scudetti|badges)"
                       r"(?![a-z])|(?<![\da-z])(\d{1,2})\s?x(?![a-z])|(?<![a-z])x\s?(\d{1,3})(?!\d)")
_GERMAN = re.compile(rf"(?<!\d)(\d{{1,3}})\s*(?:x\s*)?{_FILL}(?:sticker|bild)(?![a-z])")            # "100 Sticker Konvolut"; alone it may be sticker no. 100
_LOT_OF = r"\s*(?:di|da|of|von|mit|aus|with|con|de|x)?\s*(?:circa|ca\.?|oltre|uber|over)?\s*(\d{1,3})(?!\d)(?!\s*[,;+&/\-]\s*\d)"
_BETWEEN = "di|del|de|of|the|fifa|uefa|world|cup|calcio|football|fussball|soccer|campionato|campionati|mondo|mondiali|europei"
_CUP = r"(?:euro|em|europei|europameisterschaft|wm|wc|world cup|weltmeisterschaft|mondiali|mondiale|fifa|uefa)"
_OTHER_CUP = re.compile(rf"(?<![a-z]){_CUP}\W{{0,3}}((?:19|20)\d\d)(?!\d)|"                     # "Euro 2012", "WM 1978", "Euro 88", "USA 94"
                        r"(?<![a-z])(?:(?:euro|em|europei)\W{0,2}(?:80|88|92|96|00|04|08|12|16|20|24)|(?:wm|world cup|mondiali)\W{0,2}(?:70|74|78|82|94|98|02|06|10|14|18|22|26)|"
                        r"usa\W{0,2}94|(?:france|frankreich|francia)\W{0,2}98)(?!\d)")
_OTHER_YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)|(?<!\d)\d\d\s?/\s?\d\d(?!\d)")       # "2006", "22/23"
_NOISE = re.compile(r"(?<![a-z])(?:psa|sgc|bgs|cgc)\s*\d+(?:[.,]5)?|\d+[.,]\d\d?\s?(?:€|eur\w*)|(?<!\d)(?:19|20)\d\d(?:\s?[/\-]\s?\d\d)?(?!\d)|\(\s*#\s*\d+\s*\)")


@dataclass(frozen=True)
class Sticker:
    album: str
    number: int
    type: str
    team: str
    name: str
    wanted: bool
    important: bool
    max_eur: float | None      # the owner's own limit
    keys: tuple = field(compare=False, default=())      # (surname words, all words) of each player


@dataclass(frozen=True)
class Found:
    album: str = ""
    numbers: tuple = ()        # the stickers offered; empty for a lot = not known which
    quantity: int | None = None
    lot: bool = False
    back: bool = False         # the title says unused / with back
    how: str = ""
    teams: tuple = ()          # countries in the title
    left_out: str = ""         # why the offer is not used


def plain(text: str) -> str:
    """Lower case without accents: "Völler" -> "voller", "España" -> "espana". "Stück" must not become the English "stuck"."""
    text = re.sub(r"(?i)st(?:ü|u\u0308|ue)ck(?!e?r)", "stk", text)
    text = unicodedata.normalize("NFKD", text.replace("ß", "ss").replace("’", "'").replace("´", "'"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def words_of(text: str) -> list:
    """Words of a name; "ae/oe/ue" = "ä/ö/ü" = "a/o/u"."""
    return [re.sub(r"([aou])e", r"\1", w) for w in re.findall(r"[a-z]+", plain(text).replace("'", ""))]


def name_keys(kind: str, name: str) -> tuple:
    if not kind.startswith("Player") and kind != "Coach":
        return ()
    keys = []
    for person in name.split(" / "):
        w = words_of(re.sub(r"\(.*?\)", " ", person))
        last = [x for x in words_of(person.split()[-1]) if len(x) > 2] or w[-1:]
        keys.append((tuple(last), frozenset(w)))
    return tuple(keys)


def load_stickers(path) -> tuple:
    """-> ({album: {number: Sticker}}, problems). Only read, never written."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:                                   # saved with Excel
        text = raw.decode("cp1252")
    albums, problems = {}, []
    for r in csv.DictReader(text.splitlines(), delimiter=";"):
        r = {k: (v or "").strip() for k, v in r.items() if k}
        if not any(r.values()):
            continue
        name = f"sticker list, {r.get('album')} {r.get('number')}"
        if set(COLUMNS) - set(r) or not r["album"] or not r["number"].isdigit():
            problems.append(f"{name}: row not readable")
            continue
        price = _num(r["max_price"]) if r["max_price"] else None
        if r["max_price"] and price is None:
            problems.append(f"{name}: max_price not readable")
        s = Sticker(r["album"], int(r["number"]), r["type"], r["team"], r["name"], r["wanted"].lower() in YES,
                    r["important"].lower() in YES, price, name_keys(r["type"], r["name"]))
        if s.number in albums.setdefault(s.album, {}):
            problems.append(f"{name}: twice in the list")
        albums[s.album][s.number] = s
    return albums, problems


class Rules:
    """The words of config/stickers.json, ready to search."""
    def __init__(self, cfg: dict):
        def rx(key):
            return word_re([plain(w) for w in cfg[key]])
        self.unused, self.removed, self.choose, self.exclude = rx("unused_words"), rx("removed_words"), rx("choose_words"), rx("exclude_words")
        self.no_back = rx("no_back_words")
        self.lot, self.badge, self.team_photo = rx("lot_words"), rx("badge_words"), rx("team_words")
        self.lot_of = re.compile(f"(?:{self.lot.pattern}){_LOT_OF}")
        self.teams = {t: word_re([plain(w) for w in names]) for t, names in cfg["teams"].items()}
        self.sizes = {a: c["size"] for a, c in cfg["albums"].items()}      # a deleted row does not change them
        self.tournament, self.years = {}, {a: c["year"] for a, c in cfg["albums"].items()}
        self.albums, self.hosts = {}, {a: c["host"] for a, c in cfg["albums"].items()}
        for a, c in cfg["albums"].items():
            names, y = "|".join(re.escape(plain(n)) for n in c["names"]), str(c["year"])
            host = "|".join(re.escape(plain(t)) for t in cfg["teams"][c["host"]])
            between = rf"(?:[\W_]+(?:{_BETWEEN}|{names}|{host})(?![a-z])){{0,3}}?"             # never a player: "France Coman 84"
            after = int(y[2:]) + 1                               # "84/85" is a season
            sure = "|".join(re.escape(plain(n)) for n in c["names"] if plain(n) not in {plain(t) for t in cfg["teams"][c["host"]]})
            self.tournament[a] = re.compile(rf"(?<![a-z])(?:{sure}){between}[^a-z0-9#]*(?:{y[:2]})?{y[2:]}(?!\d|/{after})")
            self.albums[a] = (re.compile(rf"(?<![a-z])(?:{names}){between}[^a-z0-9#]*(?:{y[:2]})?{y[2:]}(?!\d|/{after})"),
                              re.compile(rf"(?<!\d)(?:{y}|'{y[2:]})\W+(?:{names})(?![a-z])"))

    def album_of(self, text: str) -> tuple:
        """-> (albums named in the text, the text without them)."""
        found = [a for a, rxs in self.albums.items() if any(r.search(text) for r in rxs)]
        for a in found:
            for r in self.albums[a]:
                text = r.sub(" ; ", text)
        return found, text

    def other_year(self, text: str, album: str) -> bool:
        """Is the title about another tournament? "Euro 88 ... France 1984" always is. "Italia 90" may also be sticker 90 of
        Italy: any other year counts then. "WM 90" is sure ("WM 90 Romario, Weltfussballer 1994")."""
        def other(rx): return any(m[1] != str(self.years[album]) for m in rx.finditer(text))
        return other(_OTHER_CUP) or not self.tournament[album].search(text) and other(_OTHER_YEAR)

    def teams_in(self, text: str, album: str) -> list:
        """Countries in the title. The host is mostly there because of the name of the album: used only when alone."""
        found, rest = [], text
        for t in sorted(self.teams, key=lambda t: t != "Northern Ireland"):      # "Irlanda del Nord" is not "Irlanda"
            if self.teams[t].search(rest):
                found.append(t)
                rest = self.teams[t].sub(" ", rest)
        return [t for t in found if t != self.hosts[album]] or found


def players_in(text: str, stickers: dict, teams: list) -> dict:
    """{number: True when the first name is there too} for each player named in the title."""
    have, hits = set(words_of(text)), {}
    for s in stickers.values():
        for last, every in s.keys:
            got = every & have
            if have & set(last) and (len(got) > 1 or max(map(len, last)) > 3):
                hits[s.number] = max(hits.get(s.number, frozenset()), frozenset(got), key=len)
    # "Carlos" is a player too, but not in "Carlos Aguilera"; "Ivan Nielsen", not the other Nielsen
    hits = {n: got for n, got in hits.items() if not any(got < other for other in hits.values())}
    fits = {n: got for n, got in hits.items() if stickers[n].team in teams}
    return {n: len(got) > 1 for n, got in (fits or hits).items()}


def numbers_in(text: str, size: int) -> tuple:
    """-> (numbers, marked with "n." / "Nr." / "#", a range like "10-50" that may also be two stickers)."""
    text = re.sub(rf"/\s*{size}(?!\d)", " ", text)
    marked = [m[1] for m in _MARKED.finditer(text)]
    source = " ; ".join(marked) if marked else text
    ints = [int(x) for x in _NUMBER.findall(source)]
    r = _RANGE.search(source)
    span = len(ints) == 2 and r is not None and int(r[2]) - int(r[1]) > 1
    return tuple(dict.fromkeys(n for n in ints if 1 <= n <= size)), bool(marked), span


def quantity_in(text: str, rules: Rules) -> tuple:
    """-> (how many stickers or None, the text without that number)."""
    for rx in (rules.lot_of, _QUANTITY):
        for m in rx.finditer(text):
            if re.search(rf"(?:{_MARK})$", text[:m.start()]):
                continue                                         # "n. 71 figurine": a number, not a quantity
            n = int(next(g for g in m.groups() if g))
            return n, text[:m.start()] + " ; " + text[m.end():]
    return None, text


def read_title(title: str, albums: dict, rules: Rules) -> Found:
    f = _read(title, albums, rules)
    if f.album and rules.other_year(plain(title), f.album) \
            and not (len(f.numbers) == 1 and albums[f.album][f.numbers[0]].type.startswith("Past")):      # "World Cup 1970" is a sticker
        return Found(left_out="another year")
    return f


def _read(title: str, albums: dict, rules: Rules) -> Found:
    text = plain(title)
    if not re.search(r"(?<![a-z])panini", text):
        return Found(left_out="not Panini")
    if rules.choose.search(text):
        return Found(left_out="choose your sticker")
    rest = rules.unused.sub(" ; ", text)
    if rules.no_back.search(text) or rules.removed.search(rest):
        return Found(left_out="removed from an album / without back")
    if rules.exclude.search(rest):
        return Found(left_out="album, packet, reprint or other brand")
    named, rest = rules.album_of(rest)
    if len(named) != 1 or named[0] not in albums:
        return Found(left_out="more than one album" if named else "not one of the albums")
    album, back = named[0], rules.unused.search(text) is not None
    stickers, rest = albums[album], _NOISE.sub(" ; ", rest)
    teams = rules.teams_in(rest, album)
    quantity, rest = quantity_in(rest, rules)
    if quantity == 1:
        quantity = None
    lot_word = rules.lot.search(text) is not None
    german = _GERMAN.search(rest) if lot_word and not quantity else None
    if german and int(german[1]) > 1 and not re.search(rf"(?:{_MARK})$", rest[:german.start()]):
        quantity, rest = int(german[1]), rest[:german.start()] + " ; " + rest[german.end():]
    numbers, marked, span = numbers_in(rest, rules.sizes[album])
    players = players_in(rest, stickers, teams)
    if not marked and len(numbers) > 1 and not lot_word and not quantity and len(set(numbers) & set(players)) == 1:
        numbers = tuple(set(numbers) & set(players))             # "128 Maradona 10": the other number is something else
    base = {"album": album, "back": back, "teams": tuple(teams)}
    if lot_word and not quantity and marked and len(numbers) == 1 and numbers[0] in players:
        lot_word = False                                         # one sticker with its number and name
    if lot_word or quantity or len(numbers) > 1:
        if re.search(r"(?<![a-z])album", text):
            return Found(left_out="album, packet, reprint or other brand")
        if span and quantity == numbers[-1] - numbers[0] + 1:
            numbers, span = tuple(range(numbers[0], numbers[-1] + 1)), False
        known = len(numbers) > 1 and not (span and quantity != 2) and quantity in (None, len(numbers))
        return Found(**base, lot=True, quantity=quantity or (len(numbers) if known else None),
                     numbers=tuple(sorted(numbers)) if known else (), how="numbers in the title" if known else "")
    return _one(rest, numbers, marked, players, stickers, teams, rules, base)


def _one(text, numbers, marked, players, stickers, teams, rules, base) -> Found:
    place = numbers and numbers[0] in stickers and stickers[numbers[0]].type in ("City", "Stadium") \
        and any(len(w) > 3 for w in set(words_of(stickers[numbers[0]].name)) & set(words_of(text)))
    if place:                                                    # "14 Napoli" is the city, not Fernando De Napoli
        return Found(**base, numbers=numbers[:1], how="number and name")
    if numbers and players and numbers[0] not in players and not marked and numbers[0] <= SHIRT:
        numbers = ()
    if numbers:
        s = stickers.get(numbers[0])
        if s is None:
            return Found(left_out="number not in the album")
        wrong = (players and s.number not in players) or (s.team and teams and s.team not in teams and s.number not in players) \
            or (rules.badge.search(text) and s.type not in ("Badge", "Emblem")) \
            or (s.type == "Badge" and rules.team_photo.search(text) and not rules.badge.search(text))
        if wrong:
            return Found(left_out="number and name do not fit")
        how = "number and name" if s.number in players else "number and country" if s.team in teams else "number only"
        return Found(**base, numbers=(s.number,), how=how)
    if len(players) == 1:
        return Found(**base, numbers=tuple(players), how="name, no number in the title: check it")
    if players:
        return Found(left_out="more than one player fits")
    if rules.badge.search(text) and len(teams) == 1:
        hits = [s.number for s in stickers.values() if s.type == "Badge" and s.team == teams[0]]
        if len(hits) == 1:
            return Found(**base, numbers=tuple(hits), how="badge and country, no number in the title: check it")
    return Found(left_out="no number or name")


_LIST = re.compile(r"(?<![\d.,])\d{1,3}(?!\d)(?:\s*(?:[,;+/&|\-]|(?<![a-z])(?:und|and|e)(?![a-z]))\s*\d{1,3}(?!\d)|\s+\d{1,3}(?![\d.,]))+")
_MISSING = re.compile(r"(?<![a-z])(?:manca\w*|mancant\w*|fehl\w*|missing|needed|gesucht|cerco)(?![a-z])")


def numbers_in_description(html: str, found: Found, albums: dict, rules: Rules) -> tuple:
    """The sticker numbers of a lot from the seller's description, () when they are not clear: at least 3 in a row,
    as many as the title says, only this album, and no list of missing stickers."""
    text = plain(re.sub(r"<[^>]*>|&nbsp;", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", html or "")))
    named, text = rules.album_of(text)
    if set(named) - {found.album} or _MISSING.search(text):
        return ()
    size, numbers = rules.sizes[found.album], set()
    for m in _LIST.finditer(_NOISE.sub(" ; ", text)):
        part = [int(x) for x in re.findall(r"\d+", m[0])]
        if len(part) >= 3 and all(1 <= n <= size for n in part):
            numbers.update(part)
    return tuple(sorted(numbers)) if numbers and found.quantity in (None, len(numbers)) else ()
