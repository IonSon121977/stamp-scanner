"""Job "stickers": which sticker a title offers, the owner's price limits, lots, and a whole run on both sites.
Titles marked "real" are from eBay (24 Dec 2026)."""

import json
from datetime import datetime, timezone

import pytest

import scan
from conftest import FIXED_STICKERS, ROOT, price_readable
from sslib import state
from sslib.ebay_api import EbayError, get_description, search_new
from sslib.sticker_job import CHECK, ONLY_NUMBER, Ebay, match, shipping_text, stickers_job
from sslib.stickers import Rules, load_stickers, numbers_in_description, read_title

RULES = json.loads((ROOT / "config" / "stickers.json").read_text(encoding="utf-8"))
WORDS = Rules(RULES)
NOW = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def albums(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(FIXED_STICKERS, encoding="utf-8")
    got, problems = load_stickers(f)
    assert problems == []
    return got


@pytest.mark.parametrize("title, album, number, how", [
    ("Figurine calciatori n.274 Scudetto Irlanda Del Nord con velina - Mexico86 Panini", "Mexico 86", 274, "number and country"),       # real
    ("Panini WM 1986 Sticker Nr. 129 Mannschaftssticker Belgien", "Mexico 86", 129, "number and country"),                             # real
    ("Panini WM 1990 Sticker Nr. 208 Romario, Weltfußballer 1994", "Italia 90", 208, "number and name"),                               # real
    ("Panini UEFA EURO 1984 France 84 EM, badge sticker #36 Wappen Frankreich", "Euro 84", 36, "number and country"),
    ("Panini World Cup 86 n. 84", "Mexico 86", 84, "number only"),
    ("Panini 1986 World Cup #84 Maradona", "Mexico 86", 84, "number and name"),
    ("Panini Italia '90 n° 128 Maradona", "Italia 90", 128, "number and name"),
    ("Panini Mondiali di calcio Italia 1990 128/448", "Italia 90", 128, "number only"),
    ("Panini Italia 90 Nr. 208 Romario", "Italia 90", 208, "number and name"),
    ("Panini WM 86 Nr. 86 Borghi", "Mexico 86", 86, "number and name"),                      # 86 is the year and the number
    ("Panini Mexiko 86 306 Voeller", "Mexico 86", 306, "number and name"),
    ("Panini Mexico 86 #84 Maradona PSA 7", "Mexico 86", 84, "number and name"),
    ("Panini 128 Maradona 10 Italia 90", "Italia 90", 128, "number and name"),                # 10 = shirt number
    ("Panini Mexico 86 1 figurine n. 84", "Mexico 86", 84, "number only"),
    ("Panini Lotto Mexico 86 n. 84 Maradona", "Mexico 86", 84, "number and name"),
    ("Panini Italia 90 14 Napoli", "Italia 90", 14, "number and name"), ("Panini Italia 90 De Napoli", "Italia 90", 50, "name, no number"),
    ("Panini Mexico 86 n. 12 World Cup 1970", "Mexico 86", 12, "number only"), ("Panini Mexico FIFA World Cup 86 n. 84", "Mexico 86", 84, "number only"),
    ("Panini Italia 90 WM 1990 n. 128 Maradona 1986", "Italia 90", 128, "number and name"),
    ("PANINI Sticker EM 1984 France Euro 84 - #36 Frankreich Badge/Wappen", "Euro 84", 36, "number and country"),             # real, as the next two
    ("Panini Fußball UEFA EM 1984 / Sammelsticker Michel Platini Frankreich #48 ungekle", "Euro 84", 48, "number and name"),
    ("Sticker 1984 Euro EM 84 Panini ungeklebt Nr. 25 Paris", "Euro 84", 25, "number"),
    ("Panini EM Frankreich 1984 Nr. 48", "Euro 84", 48, "number only"),
    ("Panini Mexico 86 n. 36 team badge Italy", "Mexico 86", 36, "number and country"),
    ("Panini WM 86 Maradona 10 Argentinien", "Mexico 86", 84, "name, no number"),
    ("Panini Mexico 86 Carlos Aguilera", "Mexico 86", 323, "name, no number"),
    ("Panini Euro 84 Morten Olsen", "Euro 84", 65, "name, no number"),
    ("Panini WM 90 Wappen Kamerun", "Italia 90", 171, "badge and country"),
    ("Panini WM 1986 Mexiko Wappen Nordirland", "Mexico 86", 274, "badge and country"),       # the host is only the name of the album
])
def test_one_sticker(albums, title, album, number, how):
    f = read_title(title, albums, WORDS)
    assert (f.left_out, f.album, f.numbers, f.lot) == ("", album, (number,), False) and f.how.startswith(how)


@pytest.mark.parametrize("title, why", [
    ("FLASH MEXICO 86 CERBAH N 301 CON VELINA ORIGINALE", "not Panini"),                                                        # real
    ("Panini FLASH Mexico 86 n. 84", "album, packet"),
    ("Panini WORLD CUP STORY 170 Sergio Daniel Batista MEXICO 86", "album, packet"),                                          # real
    ("Panini WM World Cup 1986 Mexico 86, pick badge/intro sticker - Wappen auswählen", "choose"),                               # real
    ("Panini World Cup MEXICO 86. Figurine/Stickers. Scegli dalla lista", "choose"),
    ("Panini Mexico 86 Sticker zum Aussuchen", "choose"),
    ("FIGURINA CALCIATORI PANINI MEXICO 86 N.400 INGHILTERRA SCUDETTO REC/RECOVERED", "removed"),                             # real
    ("Panini Mexico 86 n. 84 con velina recuperata", "removed"),
    ("Panini Mexico 86 n. 84 senza velina", "removed"),
    ("Panini WM 86 Nr. 84 ohne Rücken", "removed"),
    ("Panini WM 86 Nr. 84 geklebt", "removed"),
    ("Panini calciatori 1990 91 n. 84", "not one of the albums"),
    ("Panini calciatori n. 84 Mexico", "not one of the albums"),
    ("PANINI FIFA FRANCE COMAN 84 MINT", "not one of the albums"),
    ("Panini France 84 n. 23", "not one of the albums"), ("Panini France 1984 n. 23", "not one of the albums"),
    ("Panini Mexico 86 n. 84 2022/23", "another year"), ("Panini 2006 Italia 90 n. 100", "another year"),
    ("PANINI DONRUSS ELITE FIFA 2022/23 FRANCE COMAN 84 MINT", "album, packet"),                                                # real
    ("Panini Euro 2012 Italia 90 n. 100", "another year"), ("Panini Euro 96 Italia 90 n. 100", "another year"),
    ("Panini World Cup 1978 Mexico 86 n. 84", "another year"), ("Panini WM 06 Mexiko 86 n. 84", "another year"),
    ("Panini France 98 - Italia 90 n. 128 Maradona", "another year"), ("Panini USA 94 Italia 90 n. 100", "another year"),
    ("FIGURINA CALCIATORI PANINI EURO 88 - NUOVA/NEW - N.017 - FRANCE 1984", "not one of the albums"),                                    # real
    ("Figurina sticker Panini EURO 2012 Tournament #25. 1984 - France (Francia)", "not one of the albums"),                              # real
    ("Panini Euro 88 n. 23 Euro 1984 France", "another year"), ("Panini Euro 1984 n. 23 WM 1998", "another year"),
    ("Panini Euro 88 n. 17 Euro 84", "another year"),
    ("Panini Euro 84/85 n. 96", "not one of the albums"), ("Panini EM 2024 84 Mbappe", "not one of the albums"), ("Panini Euro #84 France", "not one of the albums"),
    ("Panini UEFA 84 n. 96", "not one of the albums"), ("Panini FIFA 90 n. 100", "not one of the albums"), ("Panini Europa League 84 n. 96", "not one of the albums"),
    ("ANDREAS BREHME ORIGINAL AUTOGRAMM PANINI EM 1984 Euro 84 #144 KAISERSLAUTERN", "album, packet"),                         # real, as the next four
    ("PANINI FOOT 84 - AU CHOIX - Images Originales - Collection", "choose"), ("PANINI KARTE OLYMPISCHE SPIELE VON PARIS 2024 Nr. 84", "album, packet"),
    ("N°254 USSR SSSR CCCP RECOVERY PANINI FRANCE EURO 84 FOOTBALL 1984", "removed"), ("PANINI 1984/85 FIGURINA CON VELINA ** LAUDRUP ** N. 165", "not one of"),
    ("Panini WM 86 + WM 90 Maradona", "more than one album"),
    ("Panini Mexico 86 n. 84 Rossi", "do not fit"),
    ("Panini Mexico 86 n. 84 Belgien", "do not fit"),
    ("Panini Mexico 86 n. 84 Wappen", "do not fit"),
    ("Panini Mexico 86 n. 36 squadra", "do not fit"),
    ("Panini Mexico 86 306 Maradona", "do not fit"),
    ("Panini Mexico 86 n. 300", "not in the album"),
    ("Panini Mexico 86 completo", "album, packet"),
    ("Panini Mexico 86 album con 300 figurine", "album, packet"),
    ("Panini Mexico 86 bustina", "album, packet"),
    ("Panini EM 84 Olsen", "more than one player"),
    ("Panini World Cup WM Mexico 86 original", "no number or name"),
])
def test_left_out(albums, title, why):
    assert why in read_title(title, albums, WORDS).left_out


@pytest.mark.parametrize("words, back", [
    ("con velina", True), ("nuova", True), ("ungeklebt", True), ("nicht geklebt", True), ("mit Rücken", True), ("never stuck", True), ("non recuperata", True), ("", False)])
def test_back(albums, words, back):
    f = read_title(f"Panini Mexico 86 n. 84 {words}", albums, WORDS)
    assert f.left_out == "" and f.back is back
    lines = match(f"Panini Mexico 86 n. 84 {words}", 5, albums, RULES, WORDS)[2]
    assert any("BACK UNCLEAR" in x for x in lines) is not back


@pytest.mark.parametrize("title, numbers, quantity", [
    ("Lot Panini Mexico 86: 36, 50, 84, 120", (36, 50, 84, 120), 4),
    ("Panini Mexico 86 Lotto 3 figurine n. 36 50 84", (36, 50, 84), 3),
    ("Panini WM 86 Nr. 84 + 85", (84, 85), 2),
    ("Panini Mexico 86 lotto 84-86 3 figurine", (84, 85, 86), 3),
    ("Panini Mexico 86 lotto 84-120", (), None),                      # from-to or two stickers?
    ("Panini Mexico 86 Lotto 20 figurine n. 36 50 84", (), 20),       # only some of the numbers
    ("ED.PANINI LOTTO 7 SCUDETTI ITALIA 90 CON VELINA ORIGINALI !!!!!", (), 7),          # real
    ("Panini Sticker WM Italia 90 - USA 5 Stück (#11)", (), 5),                          # real
    ("50 Panini Italia 90 Stickers", (), 50),
    ("Panini Italia 90 Konvolut", (), None),
])
def test_lots(albums, title, numbers, quantity):
    f = read_title(title, albums, WORDS)
    assert (f.left_out, f.lot, f.numbers, f.quantity) == ("", True, numbers, quantity)


@pytest.mark.parametrize("title, limit", [
    ("Panini Euro 84 n. 96", 4.99), ("Panini Mexico 86 n. 85", 3.0), ("Panini Italia 90 n. 100", 2.5),
    ("Panini Euro 84 n. 36", 10.0), ("Panini Mexico 86 n. 36", 10.0), ("Panini Italia 90 n. 171", 10.0),
    ("Panini Euro 84 n. 48", 20.0), ("Panini Mexico 86 n. 84", 70.0), ("Panini Italia 90 n. 128", 15.0),      # own prices, owner, 29 Dec 2026
    ("Panini Mexico 86 n. 50", 7.0),                                                     # another important player
    ("Panini Mexico 86 n. 306", 4.5),                                                    # max_price of the row wins
    ("Panini Euro 84 lotto n. 36, 48, 65", 8.0),                                         # 2 missing x 4
    ("Panini Mexico 86 lotto n. 36, 84, 120", 5.0), ("Panini Italia 90 lotto n. 100, 171", 5.0),
    ("Panini Italia 90 lotto 20 figurine", 24.0), ("Panini Euro 84 lotto 20 figurine", 40.0), ("Panini Mexico 86 lotto 20 figurine", 38.0),
])
def test_price_limits_of_the_owner(albums, title, limit):
    assert match(title, limit, albums, RULES, WORDS)[0]
    section, _, why = match(title, round(limit + 0.01, 2), albums, RULES, WORDS)
    assert section is None and "too expensive" in why


def test_what_the_owner_has_is_left_out(albums):
    assert match("Panini Mexico 86 n. 120", 1, albums, RULES, WORDS)[2] == "you have it"
    assert match("Panini Mexico 86 lotto n. 86, 120", 1, albums, RULES, WORDS)[2] == "lot: you have them all"
    assert match("Panini WM 86 lotto 5 figurine Belgien", 1, albums, RULES, WORDS)[2] == "lot: you have them all"
    assert match("Panini Italia 90 Konvolut", 1, albums, RULES, WORDS)[2] == "lot: no numbers and no quantity"


def test_the_lines_of_the_email(albums):
    section, place, lines = match("Panini Mexico 86 n. 84 Maradona con velina", 6, albums, RULES, WORDS)
    assert (section, place) == ("Mexico 86", 84)
    assert lines == ["no. 84 · Diego Armando Maradona · Argentina · your price for this player · max 70.00 €", "found by number and name"]
    section, _, lines = match("Panini Mexico 86 lotto n. 36, 84, 120 con velina", 5, albums, RULES, WORDS)
    assert section == "Mexico 86: lots" and lines == ["2 of 3 you miss: 36, 84", "2.50 € per sticker you miss · max 2.50 € · numbers in the title"]
    section, _, lines = match("Panini Sticker WM Italia 90 - USA 5 Stück (#11) ungeklebt", 5.5, albums, RULES, WORDS)
    assert section == CHECK and lines == ["Italia 90 · 5 stickers · 1.10 € each · max 1.20 €", "you miss from USA: 100, 106"]


def test_numbers_from_the_description(albums):
    found = read_title("Panini Mexico 86 lotto 4 figurine", albums, WORDS)
    def read(html): return numbers_in_description(html, found, albums, WORDS)
    assert read("<p>Mexico 86, n. 36, 50, 84, 120</p>") == (36, 50, 84, 120)
    assert read("36 - 50 - 84 e 120 spedizione 2,50 €") == (36, 50, 84, 120)
    assert read("n. 36, 50, 84") == ()                                    # the title says 4
    assert read("mi mancano 36, 50, 84, 120") == ()                       # what the seller looks for
    assert read("Italia 90: 36, 50, 84, 120") == ()                       # another album
    assert read("36, 50, 84, 999") == () and read("") == () and read("36, 50") == ()
    section, _, lines = match("Panini Mexico 86 lotto 4 figurine", 7.5, albums, RULES, WORDS, lambda: "36, 50, 84, 120")
    assert section == "Mexico 86: lots" and "numbers from the description: check them" in lines[1]
    assert match("Panini Mexico 86 lotto 4 figurine", 7.51, albums, RULES, WORDS, lambda: "36, 50, 84, 120")[0] is None
    asked = []
    match("Panini Mexico 86 lotto 4 figurine", 10.01, albums, RULES, WORDS, lambda: asked.append(1) or "")
    assert not asked                                                      # can never be cheap enough: no call to eBay


def test_only_a_number_is_a_section_of_its_own(albums):
    section, place, lines = match("Panini Italia 90 n. 100 nuova", 2, albums, RULES, WORDS)
    assert (section, place) == (ONLY_NUMBER, 100) and lines[0] == "Italia 90 · no. 100 · Jimmy Banks · USA · max 2.50 €"
    assert match("Panini Italia 90 n. 100 USA", 2, albums, RULES, WORDS)[0] == "Italia 90"


def test_send_again():
    offers = {"EBAY_AT": [offer(1, "Panini Mexico 86 n. 85", 3)]}
    assert len(run(Site(offers))[1]) == 1 and run(Site(offers))[1] == []
    [(_, html)] = run(Site(offers), SEND_AGAIN="1")[1]
    assert "itm/1'" in html and "Everything again" in html
    wf = (ROOT / ".github" / "workflows" / "scan_stickers.yml").read_text(encoding="utf-8")
    assert "SEND_AGAIN:         ${{ inputs.send_again && '1' || '0' }}" in wf and "default: false" in wf


def test_shipping():
    def text(value): return shipping_text({"shippingOptions": [{"shippingCost": {"value": value, "currency": "EUR"}}]})
    assert (text("5.0"), text("0.00"), shipping_text({})) == ("shipping 5.00 EUR", "free shipping", "shipping: see the offer")


def test_list_problems_are_reported_and_excel_files_are_read(tmp_path):
    f = tmp_path / "s.csv"
    f.write_bytes((FIXED_STICKERS + "yes;Euro 84;36;Badge;;x;;\nyes;Euro 84;abc;;;x;;\nyes;Euro 84;3;;;x;;cheap\n;;;;;;;\n").encode("cp1252"))
    albums, problems = load_stickers(f)
    assert albums["Mexico 86"][306].name == "Rudi Völler" and albums["Mexico 86"][306].max_eur == 4.5
    assert problems == ["sticker list, Euro 84 36: twice in the list", "sticker list, Euro 84 abc: row not readable",
                        "sticker list, Euro 84 3: max_price not readable"]


# -- eBay calls and the whole run ---------------------------------------------------------------
class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data


def offer(i, title, value, **more):
    return {"itemId": f"v1|{i}|0", "title": title, "price": {"value": str(value), "currency": "EUR"}, "buyingOptions": ["FIXED_PRICE"],
            "itemCreationDate": "2020-01-01T00:00:00.000Z", "itemWebUrl": f"https://www.ebay.at/itm/{i}", **more}


class Site:
    """Fake eBay: {marketplace: offers}."""
    def __init__(self, offers, description="", status=200):
        self.offers, self.text, self.status, self.calls = offers, description, status, []

    def post(self, url, **k):
        return Resp({"access_token": "T"})

    def get(self, url, params, headers, **k):
        self.calls.append((url, params, headers))
        if "/item/" in url:
            return Resp({"description": self.text}, self.status)
        items = self.offers.get(headers["X-EBAY-C-MARKETPLACE-ID"], [])
        return Resp({"total": len(items), "itemSummaries": items})


def run(site, now=NOW, **env):
    mails = []
    code = scan.main(now=now, env={"FORCE_RUN": "1", "JOB": "stickers", "EBAY_CLIENT_ID": "I", "EBAY_CLIENT_SECRET": "S", **env}, session=site,
                     sender=lambda s, h, c: mails.append((s, h)) or True)
    return code, mails


def test_a_whole_run_searches_both_sites_and_sends_one_email():
    both = offer(1, "Panini Mexico 86 n. 84 Maradona", 6)
    site = Site({"EBAY_AT": [both, offer(2, "Panini Mexico 86 n. 85", 3.5), offer(5, "Panini Mexico 86 n. 85 a", 1, itemGroupHref="x")],
                 "EBAY_IT": [both, offer(3, "Panini Euro 84 n. 96 Verheyen con velina", 4, itemLocation={"country": "IT"},
                                         shippingOptions=[{"shippingCost": {"value": "7.00", "currency": "EUR"}}]),
                             offer(4, "Panini Euro 84 n. 36 auction", 1, buyingOptions=["AUCTION"], currentBidPrice={"value": "10.5", "currency": "EUR"})]})
    code, [(subject, html)] = run(site)
    assert code == 0 and subject == "[STAMPS] Panini stickers: 2 new match(es)"
    assert html.count("itm/1'") == 1 and html.index("itm/3'") < html.index("itm/1'")                # by album
    assert "ebay.at + ebay.it, run 24.12.2026 10:00" in html and "shipping 7.00 EUR · from IT · ebay.it" in html
    for site_cfg in RULES["sites"]:
        calls = [(p, h) for u, p, h in site.calls if h["X-EBAY-C-MARKETPLACE-ID"] == site_cfg["marketplace"]]
        assert {p["q"] for p, _ in calls} >= {q for a in RULES["albums"].values() for q in a["queries"]}
        assert {p.get("category_ids") for p, _ in calls if " album " not in p["q"] and "leeralbum" not in p["q"] and "sammelalbum" not in p["q"]} == {site_cfg["category_ids"]}
        assert all("buyingOptions:{FIXED_PRICE|AUCTION|BEST_OFFER}" in p["filter"] for p, _ in calls)
        italy = site_cfg["marketplace"] == "EBAY_IT"
        assert all(("itemLocationCountry:IT" in p["filter"]) is italy and ("X-EBAY-C-ENDUSERCTX" in h) is italy for p, h in calls)
    record = state.load_runs(state.RUNS_F)["jobs"]["stickers"]["runs"][0]
    assert (record["status"], record["matches"], record["checked"]) == ("ok", 2, 5)


def test_an_offer_is_sent_once_and_a_price_that_went_down_is_seen():
    assert len(run(Site({"EBAY_AT": [offer(1, "Panini Mexico 86 n. 85", 3), offer(2, "Panini Mexico 86 n. 85", 9)]}))[1]) == 1
    later = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
    code, [(subject, html)] = run(Site({"EBAY_AT": [offer(1, "Panini Mexico 86 n. 85", 3), offer(2, "Panini Mexico 86 n. 85", 2)]}), later)
    assert "1 new match" in subject and "itm/2'" in html and "itm/1'" not in html
    assert state.load_sent(state.SENT_F)["stickers"] == {"v1|1|0": "2026-12-27", "v1|2|0": "2026-12-27"}       # still online: remembered longer
    assert run(Site({}))[1] == []


def test_the_description_is_read_with_the_site_of_the_offer_and_may_fail():
    lot = {"EBAY_IT": [offer(7, "Panini Mexico 86 lotto 4 figurine", 7.5)]}
    site = Site(lot, "n. 36, 50, 84, 120")
    [(_, html)] = run(site)[1]
    assert "Mexico 86: lots" in html and "3 of 4 you miss: 36, 50, 84" in html
    [(url, _, headers)] = [c for c in site.calls if "/item/" in c[0]]
    assert url.endswith("/item/v1%7C7%7C0") and headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT"
    code, mails = run(Site({"EBAY_IT": [offer(8, "Panini Mexico 86 lotto 4 figurine", 6)]}, status=404))
    assert code == 0 and CHECK in mails[0][1]                              # 1.50 each: still shown, numbers not known


def test_the_number_of_descriptions_is_limited(albums, tmp_path):
    rules = dict(RULES, max_descriptions=1, albums={a: dict(x, unknown_lot_max_eur=1.5) for a, x in RULES["albums"].items()})
    (tmp_path / "r.json").write_text(json.dumps(rules), encoding="utf-8")
    (tmp_path / "s.csv").write_text(FIXED_STICKERS, encoding="utf-8")
    site = Site({"EBAY_AT": [offer(i, "Panini Mexico 86 lotto 4 figurine", 7.5) for i in (1, 2, 3)]}, "36, 50, 84, 120")
    job = {"name": "stickers", "type": "stickers", "list": str(tmp_path / "s.csv"), "rules": str(tmp_path / "r.json"), "max_pages": 2}
    got = stickers_job(job, {"marketplace": "EBAY_AT", "page_limit": 200, "max_pages": 1}, {}, Ebay("T", None, {"page_limit": 200}, site))
    assert len([c for c in site.calls if "/item/" in c[0]]) == 1 and len(got["matches"]) == 1


def test_titles_that_may_be_good_are_in_the_log(caplog):
    caplog.set_level("INFO")
    run(Site({"EBAY_AT": [offer(i, f"Panini Mexico 86 original {'abcdefgh'[i % 8] * (i + 2)}", 1) for i in range(45)] + [offer(99, "Panini Mexico 86 n. 120", 1)]}))
    lines = [r.message for r in caplog.records if "no number or name: Panini" in r.message]
    assert len(lines) == 40 and not any("n. 120" in r.message for r in caplog.records)


def test_errors_are_shown_and_the_rest_is_still_sent(tmp_path):
    class Half(Site):
        def get(self, url, params, headers, **k):
            if headers["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT":
                return Resp({}, 400)
            return super().get(url, params, headers, **k)
    code, mails = run(Half({"EBAY_AT": [offer(1, "Panini Mexico 86 n. 85", 3)]}))
    assert code == 1 and len(mails) == 1
    record = state.load_runs(state.RUNS_F)["jobs"]["stickers"]["runs"][0]
    assert record["status"] == "error" and "on ebay.it: search failed: HTTP 400" in record["error"]
    code, _ = run(Site({}), EBAY_CLIENT_ID="")
    assert code == 1


def test_an_unknown_album_is_a_problem(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(FIXED_STICKERS + "yes;Euro 88;1;;;x;;\n", encoding="utf-8")
    job = {"name": "stickers", "type": "stickers", "list": str(f), "rules": "config/stickers.json", "max_pages": 2}
    got = stickers_job(job, {}, {}, Ebay("T", None, {"page_limit": 200}, Site({})))
    assert got["errors"] == ["sticker list: unknown album Euro 88"] and got["entries"] == FIXED_STICKERS.count("yes;Euro") + FIXED_STICKERS.count("yes;Mex") + FIXED_STICKERS.count("yes;Ital")


def test_the_other_jobs_search_as_before():
    site = Site({})
    search_new("T", "x", "1", {"marketplace": "EBAY_AT", "page_limit": 200, "max_pages": 1}, None, site)
    [(_, params, headers)] = site.calls
    assert "filter" not in params and headers == {"Authorization": "Bearer T", "X-EBAY-C-MARKETPLACE-ID": "EBAY_AT"}
    with pytest.raises(EbayError):
        get_description("T", "1", {"marketplace": "EBAY_AT"}, Site({}, status=404))


def test_stickers_run_only_when_named(monkeypatch):
    ran = []
    monkeypatch.setattr(scan, "get_token", lambda *a: "T")
    monkeypatch.setattr(scan, "run_job", lambda job, *a, **k: ran.append(job["name"]) or {"status": "ok", "health": []})
    scan.main(now=NOW, env={"FORCE_RUN": "1"}, sender=lambda *a: True)
    assert "romania" in ran and "stickers" not in ran


# -- the owner's list and settings --------------------------------------------------------------
def test_the_real_list_is_readable():
    """Only what the job needs: the owner changes "wanted", "important", "max_price" and may delete rows."""
    path = ROOT / "data" / "stickers" / "panini.csv"
    albums, problems = load_stickers(path)
    assert problems == [] and set(albums) <= set(RULES["albums"])
    assert {a: c["size"] for a, c in RULES["albums"].items()} == {"Euro 84": 258, "Mexico 86": 427, "Italia 90": 448}
    assert all(1 <= n <= RULES["albums"][a]["size"] for a, s in albums.items() for n in s)
    for s in (s for a in albums.values() for s in a.values()):
        assert s.name and s.type and (not s.team or s.team in RULES["teams"]), s
    assert all(price_readable(line.split(";")[7]) for line in path.read_text(encoding="utf-8-sig").splitlines()[1:])
    for title, album, number in (("Zico - Brasile - figurina n. 250 con velina - Calciatori Panini Mexico 86", "Mexico 86", 250),
                                 ("Mircea Rednic EM 1984 Euro 84 Panini Romania 189 Panini Sticker", "Euro 84", 189),
                                 ("FIGURINE PANINI ITALIA 90 SCUDETTO UAE EMIRATES n 305 CON VELINA", "Italia 90", 305)):       # real
        if number in albums.get(album, {}):
            assert (read_title(title, albums, WORDS).album, read_title(title, albums, WORDS).numbers) == (album, (number,))


def test_settings_agreed_with_the_owner():
    assert [(s["marketplace"], s["category_ids"]) for s in RULES["sites"]] == [("EBAY_AT", "9831"), ("EBAY_IT", "141755")]
    assert all(len(q) <= 100 for a in RULES["albums"].values() for q in a["queries"])                  # eBay's limit for q
