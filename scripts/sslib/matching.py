"""matching.py -- does an eBay title offer one of the owner's missing sets, at or under the max price?

A listing matches a want-list entry when ALL of these hold:
  - the title names the country (config "country_words" of the job)
  - the title has a mint word (**, *, postfrisch, MNH, ungebraucht, Falz, ...) and no used /
    cover word (gestempelt, used, FDC, Brief, ...)
  - a Michel reference in the title has exactly the entry's range: the complete set, no more,
    no less ("Mi. 303-307" = entry 303-307; "Mi. 303-306" and "Mi. 300-310" do not match)
  - the variant letter is the same (X/Y, A/B, x, ...; none = none). Sets since 2011 (rows with a face value in RON):
    "A" is the normal perforated set, so "8018-21 A" is the entry 8018-8021
  - an entry "Block 624 I+II" needs both types in the title; "Block 624" is any one of them
  - "Block" entries match only "Block / Bl." references, other entries only Michel numbers
  - "Kleinbogen" and "Zf" (Zierfeld / vignette) must be in the title exactly when the entry has them
  - the price (current bid for auctions) is in EUR and at or under the entry's max price
Numbers count only after a Michel marker (Mi, Mi.Nr., MiNr, Michel, Michel-Nr. ...) or a Block
marker (Block, Bl.); a bare number could be a year or a price.
"""

import re
from dataclasses import dataclass

from .wantlist import PAIR

_LETTER_BEFORE = r"(?<![^\W\d_])"
_NO_LETTER_AFTER = r"(?![^\W\d_])"
_MICHEL = re.compile(_LETTER_BEFORE + r"(?:michel|mi)(?:[\s.\-]*(?:nr|no)" + _NO_LETTER_AFTER +
                     r")?[\s.:\-]*(?=\d)", re.I)
_BLOCK = re.compile(_LETTER_BEFORE + r"(?:block|bloc|blok|blk|bl)[\s.]*(?:nr[\s.]*)?(?=\d)", re.I)
_REF = re.compile(r"(?P<a>\d{1,5})(?P<va>[a-z](?![^\W\d_]))?"
                  r"(?:\s*(?:-|–|/|bis)\s*(?P<b>\d{1,5})(?P<vb>[a-z](?![^\W\d_]))?)?"
                  r"(?:\s+(?P<vs>[abxy])(?![\w]))?(?!\d)", re.I)
# "Block 4+1" = four stamps and a label, "Block 10 LEI" = a value, "Block 4 stamps" = a quantity: not a block number,
# unless Michel stands before it ("Mi. Bl. 909 Stamp Day")
_MI_BEFORE = re.compile(_LETTER_BEFORE + r"(?:michel|mi)[\s.:#\-]*(?:(?:nr|no)[\s.:]*)?$", re.I)
_NO_BLOCK = re.compile(r"[.,]\d|\s*(?:lei|leu|l|bani|ban|€|eur|euro|pf|dm|stamps?(?!\s+day)|timbres?|marken?|briefmarken?|werte?|values?|valori|valeurs?|v(?!\.)|stück|stk)(?![^\W\d_])", re.I)
_SEP = re.compile(r"\s*(?:,|;|\+|&|u\.|und(?!\w))\s*", re.I)


_BOTH_TYPES = r"(?<!\d){}\s*I\s*(?:\+|&|/|,|-|u\.|und|and)\s*(?:(?:block|bl)[\s.]*)?(?:{}\s*)?II(?!\w)"


@dataclass(frozen=True)
class Ref:
    start: int
    end: int
    variant: str      # lower case, "" if none
    block: bool
    text: str         # the part of the title it was read from


def _ref(m, block: bool):
    a, b = m.group("a"), m.group("b")
    if b and len(b) < len(a):                       # "1162-64" -> 1162-1164
        b = a[:len(a) - len(b)] + b
    start, end = int(a), int(b or a)
    if end < start:
        return None
    va, vb, vs = (m.group(k) or "" for k in ("va", "vb", "vs"))
    if va and vb and va.lower() != vb.lower():
        return None
    return start, end, (va or vb or vs).lower()


def find_refs(title: str) -> list:
    """Every Michel / Block reference in a title, lists included ("Mi. 303-307, 320-328")."""
    refs = []
    for marker, block in ((_MICHEL, False), (_BLOCK, True)):
        for mk in marker.finditer(title):
            pos, found = mk.end(), []
            end = pos
            while True:
                m = _REF.match(title, pos)
                if not m:
                    break
                r = _ref(m, block)
                if r:
                    found.append(r)
                pos = end = m.end()
                sep = _SEP.match(title, pos)
                if not sep:
                    break
                pos = sep.end()
            text = title[mk.start():pos].strip(" ,;+&")
            if block and found and not _MI_BEFORE.search(title[:mk.start()]) and (_NO_BLOCK.match(title, end) or ("+" in text and any(r[0] <= found[0][0] for r in found[1:]))):
                continue
            refs += [Ref(s, e, v, block, text) for s, e, v in found]
    return refs


def word_re(words: list):
    """Whole words, case-insensitive. A trailing * after a letter means "word starts with"
    ("Sammlung*" also finds "Sammlungen"); "*" and "**" alone are the mint signs."""
    parts = []
    for w in words:
        prefix = len(w) > 1 and w.endswith("*") and w[-2].isalnum()
        w = w[:-1] if prefix else w
        p = re.escape(w)
        if w[:1].isalnum():
            p = _LETTER_BEFORE + p
        if w[-1:].isalnum() and not prefix:
            p = p + _NO_LETTER_AFTER
        parts.append(p)
    return re.compile("|".join(parts), re.I) if parts else re.compile(r"(?!x)x")


def used_re(words: list):
    """word_re for the used / hinged words, but "never hinged", "not hinged", "ohne Falz" and "falzlos" mean the opposite."""
    return re.compile(r"(?<!never[\s\-])(?<!not[\s\-])(?<!non[\s\-])(?<!ohne\s)(?!falzlos)(?:" + word_re(words).pattern + ")", re.I)


@dataclass(frozen=True)
class Words:
    mint: object
    used: object
    kleinbogen: object
    zf: object


def compile_words(cfg: dict) -> Words:
    w = cfg["words"]
    return Words(word_re(w["mint"]), word_re(w["used"]), word_re(w["kleinbogen"]), word_re(w["zf"]))


def title_ok(title: str, country_words: list, words: Words) -> bool:
    """country_words empty = no country check (the eBay category already decides the country)."""
    low = title.lower()
    return ((not country_words or any(c.lower() in low for c in country_words))
            and words.mint.search(title) is not None and words.used.search(title) is None)


def _same_version(e, r, title: str) -> bool:
    if e.extra == PAIR and not re.search(_BOTH_TYPES.format(e.start, e.start), title, re.I):
        return False
    return r.variant == e.variant.lower() or (r.variant == "a" and not e.variant and e.nominal_ron is not None)


def match_listing(title: str, price, entries: list, country_words: list, words: Words) -> list:
    """-> [(entry, ref text)] for every entry this listing matches (empty = no match)."""
    if price is None or not title_ok(title, country_words, words):
        return []
    refs = find_refs(title)
    if not refs:
        return []
    kb = words.kleinbogen.search(title) is not None
    zf = words.zf.search(title) is not None
    hits = []
    for e in entries:
        if price > e.max_eur + 1e-9:
            continue
        if (e.kind == "Kleinbogen") != kb or (e.extra.lower() == "zf") != zf:
            continue
        for r in refs:
            if (r.block == (e.kind == "Block") and r.start == e.start and r.end == e.end
                    and _same_version(e, r, title)):
                hits.append((e, r.text))
                break
    return hits
