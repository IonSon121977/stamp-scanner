"""sticker_more.py -- job "stickers": Panini albums, and lots of tournaments without a list of missing stickers (owner, 29 Dec 2026).

Settings: config/stickers.json "more". One "cup" is one tournament:
  album_max_eur   albums up to this price. Empty ones and ones with stickers in them; "complete" ones only with "complete_ok"
                  (WM 1974). The e-mail says what the title tells about the state. Reprints and other brands are left out
  lot_max_eur     lots of loose stickers up to this price for one sticker. Not known which ones the owner misses: check the photo
Albums are searched in all eBay categories, lots in the sticker categories of the job.
"""

import re

from .stickers import _MARKED, _OTHER_CUP, _OTHER_YEAR, Rules, _read, plain, read_title
from .matching import word_re

_ALBUM = re.compile(r"(?<![a-z])[a-z]*alb(?:ums?|en|umi|i|o)(?![a-z])")
_FOR_ALBUM = re.compile(r"(?<![a-z])(?:aus|from|da|dal|dall'|per|for|fur|nel|im)\s?(?:the |das |dem |l'|il |ein |einem )?(?:[a-z]+\s)?[a-z]*alb(?:um|en|i|o)(?![a-z])")
# "Baltacha n. 244 album calciatori Euro 88 con velina": one sticker, "album" only says which collection it is from
_ONE_STICKER = re.compile(r"(?<![a-z])(?:velin[ae]|figurina|figurita|figura|scudetto|badge|wappen|mit ruck(?!sendung)\w*|with back)(?![a-z])")
_RECOVERED = re.compile(r"(?<![a-z])(?:recover\w*|recuper\w*|recup|rec|removed|rimoss\w*|staccat\w*|abgelost\w*)(?![a-z])")
_STICKERS_OF = re.compile(r"(?<![a-z])album\s+stickers?(?![a-z])")            # "Mexico 86 Album Stickers Bulgaria", not "Sticker Album"
_EDITION = re.compile(r"(?<![a-z])(?:ausgabe|edition|edizione|version\w*)(?![a-z])")
_FILLER = re.compile(r"(?<![a-z])(?:panini|stickers?|figurine?|leer\w*|empty|vuot[oa]|original\w*|offici?al\w*|offiziell\w*|komplett\w*|complet\w*)(?![a-z])")
_PERCENT = re.compile(r"(?<!\d)\d\d?\s?%")                      # "80% voll"
PARTLY = "with stickers, not complete"
SURE = ("number and name", "number and country")


class More:
    def __init__(self, rules: dict, albums: dict, words: Rules):
        more = rules["more"]
        self.cups, self.albums, self.words = more["cups"], albums, words
        self.read = Rules(dict(rules, albums=self.cups))
        self.lots = {c: {} for c, x in self.cups.items() if "lot_max_eur" in x}

        def rx(names): return word_re([plain(w) for w in names])
        fine = set(more["album_fine_words"])
        self.other = rx([w for w in rules["exclude_words"] if w not in fine] + more["album_exclude_words"])
        self.states = [("empty", rx(more["empty_words"])), (PARTLY, rx(more["partly_words"])), ("complete", rx(more["complete_words"]))]

    def sections(self) -> list:
        return [lot_section(c) for c in self.lots] + [album_section(c) for c, x in self.cups.items() if "album_max_eur" in x]

    def searches(self, rules: dict) -> list:
        """Settings for sticker_job.collect: lots in the usual categories, albums everywhere."""
        everywhere = [dict(s, category_ids="") for s in rules["sites"]]
        return [dict(rules, albums={c: {"queries": x["lot_queries"]} for c, x in self.cups.items() if c in self.lots}),
                dict(rules, sites=everywhere, albums={c: {"queries": x["album_queries"]} for c, x in self.cups.items() if "album_max_eur" in x})]

    def another_year(self, text: str, cups: list) -> bool:
        """`text` without the names of the cups: does it still name another tournament or year?"""
        years = {str(self.cups[c]["year"]) for c in cups}
        return any(m[1] not in years for rx in (_OTHER_CUP, _OTHER_YEAR) for m in rx.finditer(text))

    def match(self, title: str, price: float):
        """-> (section, place in it, lines) or (None, 0, why not); None = not an album or lot of these cups: the usual rules decide."""
        text = plain(title)
        if not re.search(r"(?<![a-z])panini", text):
            return None
        if _ALBUM.search(text) and not any(rx.search(text) for rx in (_FOR_ALBUM, _MARKED, _ONE_STICKER, _RECOVERED)):
            f = read_title(title, self.albums, self.words)
            if not (f.numbers and (f.how in SURE or not self._state(text))):      # "84 Maradona, Album Mexico 86" is a sticker
                return self._album(text, price)
        cups, rest = self.read.album_of(text)
        if len(cups) != 1 or cups[0] not in self.lots:
            return None
        return self._lot(title, rest, cups[0], price)

    def _state(self, text: str) -> str:
        return PARTLY if _PERCENT.search(text) else next((name for name, rx in self.states if rx.search(text)), "")

    def _album(self, text: str, price: float):
        cups, rest = self.read.album_of(_FILLER.sub(" ", _ALBUM.sub(" ", text)))
        cups = [c for c in cups if "album_max_eur" in self.cups[c]]
        if not cups:
            return None
        if self.other.search(text) or self.words.choose.search(text):
            return None, 0, "album: reprint, other brand or a choice"
        if self.another_year(rest, cups):
            return None, 0, "album: another year"
        state = self._state(text)
        teams = {t for c in cups for t in self.read.teams_in(rest, c)} - {self.cups[c]["host"] for c in cups}
        if not state and (_STICKERS_OF.search(text) or teams and not _EDITION.search(text)):
            return None, 0, "album: stickers of a team, not the album"
        if state == "complete" and not all(self.cups[c].get("complete_ok") for c in cups):
            return None, 0, "album: complete"
        top = max(self.cups[c]["album_max_eur"] for c in cups)
        if price > top + 1e-9:
            return None, 0, "album: too expensive"
        return album_section(cups[0]), price, [f"Album {' + '.join(cups)} · {state or 'the title does not say if it is empty: check the photo'} · max {top:.2f} €"]

    def _lot(self, title: str, rest: str, cup: str, price: float):
        f = _read(title, self.lots, self.read)
        if f.left_out:
            return None, 0, f.left_out
        if self.another_year(rest, [cup]):
            return None, 0, "another year"
        if not f.quantity:
            return None, 0, f"{cup}: no lot, or the quantity is not in the title"
        each, top = price / f.quantity, self.cups[cup]["lot_max_eur"]
        if each > top + 1e-9:
            return None, 0, "lot: numbers not known, too expensive"
        return lot_section(cup), each, [f"{cup} · {f.quantity} stickers · {each:.2f} € each · max {top:.2f} €"] \
            + ([] if f.back else ["BACK UNCLEAR: the title does not say that the back is still there"])


def lot_section(cup: str) -> str:
    return f"{cup}: lots (no list of what you miss)"


def album_section(cup: str) -> str:
    return f"Albums: {cup}"
