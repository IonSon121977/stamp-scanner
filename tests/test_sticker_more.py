"""Panini albums and lots of tournaments without a list, the owner's prices of 29 Dec 2026 (sticker_more.py)."""

import json

import pytest

from conftest import FIXED_STICKERS, ROOT
from sslib.sticker_job import CHECK, limit_of
from sslib.sticker_more import More, album_section, lot_section
from sslib.stickers import Rules, load_stickers, read_title
from test_stickers import Site, offer, run

RULES = json.loads((ROOT / "config" / "stickers.json").read_text(encoding="utf-8"))
CUPS = RULES["more"]["cups"]


@pytest.fixture(scope="module")
def more(tmp_path_factory):
    f = tmp_path_factory.mktemp("s") / "s.csv"
    f.write_text(FIXED_STICKERS, encoding="utf-8")
    return More(RULES, load_stickers(f)[0], Rules(RULES))


# -- albums ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("title, cup, state", [
    ("PANINI EURO 84 FRANCE EMPTY STICKER ALBUM", "Euro 84", "empty"), ("Panini EM 88 Album leer", "Euro 88", "empty"), ("Panini Euro 88 Leeralbum komplett", "Euro 88", "empty"),
    ("Panini WM 1990 Italia 90 Album leer", "Italia 90", "empty"), ("Album Panini Messico 86 vuoto", "Mexico 86", "empty"), ("Panini Euro 92 Sammelalbum Schweden 1992 ohne Sticker", "Euro 92", "empty"),
    ("Panini Mexico 86 Album fast komplett, 5 fehlen", "Mexico 86", "with stickers, not complete"), ("Panini WM 86 Album teilweise beklebt", "Mexico 86", "with stickers, not complete"),
    ("Panini Euro 84 Album 80% voll", "Euro 84", "with stickers, not complete"), ("Panini Italia 90 album incompleto", "Italia 90", "with stickers, not complete"),
    ("Album Panini Europa 88", "Euro 88", "the title does not say"), ("Panini Euro 84 Album 80 Sticker eingeklebt", "Euro 84", "the title does not say"), ("Panini Mexico 86 Album leer Maradona", "Mexico 86", "empty"),
    ("Panini WM Album 1974 komplett", "WM 1974", "complete"), ("Album figurine Panini Monaco 74 completo", "WM 1974", "complete"), ("Panini München 74 Sammelalbum leer", "WM 1974", "empty"),
    ("Panini Euro 84 + Mexico 86 zwei Alben leer", "Euro 84", "empty"), ("Panini Leeralbum EM 88 + 5 Tüten", "Euro 88", "empty"),
    ("Album WM Panini Sticker 1974 leer", "WM 1974", "empty"), ("Panini EM 88 Leeralbum, Poster fehlt", "Euro 88", "empty")])
def test_albums(more, title, cup, state):
    section, place, [line] = more.match(title, 40)
    assert (section, place) == (album_section(cup), 40) and f"· {state}" in line


@pytest.mark.parametrize("title, why", [
    ("Panini Album WM 74 Reprint", "reprint"), ("Panini Mexico 86 Album PDF", "reprint"), ("Panini Mexico 86 Album Auswahl", "reprint"), ("Panini Euro 88 Album komplett", "complete"), ("Panini Mexico 86 complete album", "complete"),
    ("Panini Album WM 1974 und WM 1978", "another year"), ("Panini Album Euro 88 Neu 2018", "another year")])
def test_albums_left_out(more, title, why):
    section, _, reason = more.match(title, 5)
    assert section is None and why in reason


@pytest.mark.parametrize("title", ["Euro 88 Leeralbum Topps", "Panini Album WM 1978 Argentina", "Panini Bundesliga 88 Leeralbum", "Panini USA 94 Album leer", "Panini Mexico 86 n. 84 Maradona", "Panini Euro 84 lot 20 stickers",
                                   "Panini Mexico 86 Nr. 84 Maradona Album 1986", "Panini Mexico 86 Maradona aus Album", "Panini Mexico 86 n. 84 dall'album", "Panini Mexico 86 album 84 Maradona", "Panini Mexico 86 Album Maradona", "Panini Mexico 86 Album 84 Maradona, full back",
                                   "ARGENTINA BURRUCHAGA N. 85 album CALCIATORI MEXICO 86 PANINI NUOVA CON VELINA"])
def test_the_usual_rules_decide(more, title):
    got = more.match(title, 5)
    assert got is None or (title.startswith("Panini USA") and got[0] is None)


@pytest.mark.parametrize("cup, top", [("Euro 84", 40), ("Mexico 86", 40), ("Euro 88", 40), ("Italia 90", 40), ("Euro 92", 40), ("WM 1974", 149.99)])
def test_album_prices_of_the_owner(more, cup, top):
    assert more.match(f"Panini {cup} Album leer", top)[0] == album_section(cup)
    assert more.match(f"Panini {cup} Album leer", top + 0.01) == (None, 0, "album: too expensive")


@pytest.mark.parametrize("title", [
    "RUSSIA BALTACHA N. 244 album CALCIATORI EURO 88 PANINI NUOVA CON VELINA BUSTINA",                     # real, the owner's report of 29 Dec 2026
    "RUSSIA BALTACHA N. 244 album CALCIATORI EURO 88 PANINI", "BALTACHA album CALCIATORI EURO 88 PANINI NUOVA CON VELINA", "Figurina BALTACHA album CALCIATORI EURO 88 PANINI", "ITALIA SCUDETTO album CALCIATORI EURO 92 PANINI",
    "Panini Euro 88 Album Baltacha #244", "Panini EM 88 Album Baltacha mit Rückseite",
    "Panini Mexico 86 World Cup Football Album Stickers BULGARIA team Pro Recovered",                         # real, the same day
    "Panini Mexico 86 Album BULGARIA team Recovered", "Panini Mexico 86 World Cup Football Album Stickers", "Panini Mexico 86 Album Bulgaria team", "Album calciatori Panini Euro 88 Italia recuperate",
    "Panini Euro 88 Album recovered", "SCUDETTO SVEZIA album EURO 92 PANINI"])
def test_one_sticker_for_an_album_is_no_album(more, title):
    got = more.match(title, 2)
    assert got is None or got[0] is None


def test_an_album_with_its_figurine_is_still_an_album(more):
    assert more.match("Album figurine calciatori Panini Euro 88 vuoto", 20)[0] == more.match("Panini Euro 88 Sticker Album", 20)[0] == album_section("Euro 88")
    for title in ("Panini Mexico 86 Album Stickers empty", "Panini Mexico 86 Album Deutschland leer", "Panini Mexico 86 Album deutsche Ausgabe Deutschland", "Panini Mexico 86 Album Mexiko"):
        assert more.match(title, 20)[0] == album_section("Mexico 86"), title
    assert more.match("Panini Euro 88 Album Germany", 20)[0] == album_section("Euro 88")


def test_two_albums_the_higher_price_counts(more):
    assert more.match("Panini WM 1974 + Euro 84 Alben", 100)[2][0].endswith("max 149.99 €")


# -- lots ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("title, cup, n", [
    ("Panini EM 88 Konvolut 50 Sticker", "Euro 88", 50), ("Panini Euro 88 lot 50 stickers", "Euro 88", 50), ("Panini Europei 1992 lotto 30 figurine", "Euro 92", 30), ("Panini USA 94 100 Sticker Konvolut", "USA 94", 100),
    ("Panini WM 94 100 verschiedene Sticker Lot", "USA 94", 100), ("Panini World Cup 94 20 stickers unused", "USA 94", 20), ("Panini Euro 92 n. 5, 8, 12, 40", "Euro 92", 4)])
def test_lots_up_to_140_for_one_sticker(more, title, cup, n):
    section, place, lines = more.match(title, n * 1.4)
    assert section == lot_section(cup) and place == pytest.approx(1.4) and lines[0] == f"{cup} · {n} stickers · 1.40 € each · max 1.40 €"
    assert more.match(title, n * 1.4 + 0.02) == (None, 0, "lot: numbers not known, too expensive")
    assert (len(lines) == 1) is ("unused" in title)


@pytest.mark.parametrize("title, why", [
    ("Panini Euro 88 n. 120 Gullit", "number not in the album"), ("Panini EM 92 30 Sticker", "number not in the album"), ("Panini USA 94 Konvolut", "no lot"), ("Panini USA 94 Konvolut Nr. 30 Sticker", "no lot"), ("Panini Euro 88 lot 50 stickers without back", "removed"),
    ("Panini Euro 88 lot 50 recovered stickers", "removed"), ("Panini Euro 88 lot 50 stickers choose", "choose"), ("Panini Euro 88 lot 50 stickers WM 1978", "another year"), ("Panini Euro 88 lot 50 stickers Topps", "other brand")])
def test_lots_left_out(more, title, why):
    section, _, reason = more.match(title, 1)
    assert section is None and why in reason


def test_german_quantity_needs_a_lot_word():
    words, albums = Rules(RULES), {"Mexico 86": {}, "Euro 84": {}, "Italia 90": {}}
    f = read_title("Panini Mexico 86 100 Sticker Konvolut", albums, words)
    assert (f.lot, f.quantity, f.numbers) == (True, 100, ())
    assert read_title("Panini Mexico 86 3 Sticker Konvolut 5, 8, 12", albums, words).numbers == (5, 8, 12)
    assert read_title("Panini Mexico 86 Konvolut Nr. 100 Sticker", albums, words).quantity is None and not read_title("Panini Mexico 86 100 Sticker", albums, words).lot


# -- prices of single players ------------------------------------------------------------------------
def test_player_prices_of_the_owner():
    albums = load_stickers(ROOT / "data" / "stickers" / "panini.csv")[0]
    for album, number, name, top in (("Italia 90", 167, "Hagi", 10), ("Mexico 86", 84, "Maradona", 70), ("Italia 90", 128, "Maradona", 15), ("Euro 84", 48, "Platini", 20), ("Mexico 86", 175, "Platini", 10)):
        s = albums.get(album, {}).get(number)                         # the owner may delete a row or set a price in it
        assert RULES["player_max_eur"][album][str(number)] == top
        assert s is None or (name in s.name and (s.max_eur is not None or limit_of(s, RULES) == (top, "your price for this player")))
    assert sum(map(len, RULES["player_max_eur"].values())) == 5


# -- the whole run ----------------------------------------------------------------------------------
def test_albums_are_searched_everywhere_and_lots_in_the_sticker_categories():
    site = Site({"EBAY_AT": [offer(1, "Panini Euro 88 Leeralbum", 30), offer(2, "Panini WM 74 Album komplett", 120), offer(3, "Panini EM 92 lot 50 stickers", 50), offer(4, "Panini Euro 84 lot 15 stickers", 23),
                             offer(5, "Panini Mexico 86 n. 85", 2), offer(6, "Panini Euro 88 Leeralbum", 50)]})
    code, [(subject, html)] = run(site)
    assert code == 0 and "5 new match(es)" in subject and "itm/6'" not in html
    places = [html.index(x) for x in ("itm/5'", CHECK, "itm/4'", lot_section("Euro 92"), "itm/3'", album_section("WM 1974"), "itm/2'", album_section("Euro 88"), "itm/1'")]
    assert places == sorted(places)
    for market, category in (("EBAY_AT", "9831"), ("EBAY_IT", "141755")):
        asked = {p["q"]: p.get("category_ids") for _, p, h in site.calls if "q" in p and h["X-EBAY-C-MARKETPLACE-ID"] == market}
        for cup in CUPS.values():
            assert all(asked[q] is None for q in cup.get("album_queries", [])) and all(asked[q] == category for q in cup.get("lot_queries", []))
    italy = [p for _, p, h in site.calls if "q" in p and h["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT"]
    assert all("itemLocationCountry:IT" in p["filter"] for p in italy)
    assert run(site)[1] == []                                              # each offer once


def test_an_error_in_the_new_searches_is_shown():
    class NoAlbums(Site):
        def get(self, url, params, headers, **k):
            return super().get(url, params, headers, **k) if "leeralbum" not in params.get("q", "") else type("R", (), {"status_code": 400})()
    code, mails = run(NoAlbums({"EBAY_AT": [offer(5, "Panini Mexico 86 n. 85", 2)]}))
    assert code == 1 and len(mails) == 1


def test_settings_agreed_with_the_owner():
    assert {c: x.get("album_max_eur") for c, x in CUPS.items()} == {"WM 1974": 149.99, "Euro 84": 40, "Mexico 86": 40, "Euro 88": 40, "Italia 90": 40, "Euro 92": 40, "USA 94": None}
    assert {c: x["lot_max_eur"] for c, x in CUPS.items() if "lot_max_eur" in x} == {"Euro 88": 1.4, "Euro 92": 1.4, "USA 94": 1.4}
    assert {a: x["unknown_lot_max_eur"] for a, x in RULES["albums"].items()} == {"Euro 84": 2.0, "Mexico 86": 1.9, "Italia 90": 1.2} and [c for c, x in CUPS.items() if x.get("complete_ok")] == ["WM 1974"]
    assert all(len(q) <= 100 and q.startswith("panini ") for x in CUPS.values() for q in x.get("album_queries", []) + x.get("lot_queries", []))
