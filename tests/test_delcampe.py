"""Job "wwf_delcampe": the cheapest Delcampe offers for the sets of the WWF list. Pages and titles are invented in Delcampe's style."""

import json
from datetime import date, datetime, timedelta, timezone
from html import escape

import pytest
import requests

import scan
from conftest import ROOT, SET_HEAD
from sslib import delcampe, health, offers, state
from sslib.countries import country_of_worldwide
from sslib.delcampe import price_eur, read_category, read_page
from sslib.html_email import matches_html
from sslib.offers import CATEGORY, INCOMPLETE, TITLE, cheapest, offers_job, read_title
from sslib.setlist import load_sets
from sslib.theme import compile_rules

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "wwf_delcampe")
EXCLUDED = compile_rules(CFG).countries
RATES = {"EUR": 1.0, "USD": 1.07, "GBP": 0.84}
ROWS = """yes;Sierra Leone;1983;713-716;;Chimpanzee;set;4;;12.00;WWF list;;
yes;Palau;1983;20-23;;Whales;sheet;4;;5.00;WWF list;;
yes;Grenada;1984;1299-1302;;Fish;set;4;;20.00;WWF list;;
yes;Grenada;2014;6866-6869;;Whitetip Shark;set;4;;;;;
yes;Fiji;2004;Block 45;;Pacific Tunas;block;1;;7.00;WWF list;;
yes;Nauru;2008;690-693?;;Frigate Bird;set;4;;6.50;WWF list;;
yes;Estonia;2010;;;;set;;;8.00;WWF list;;
yes;Falkland Islands;1991;538-541;;King Penguin;set;4;;12.00;WWF list;;
yes;Falkland Islands;1991;538-543;;King Penguin;set;6;;16.00;WWF list;;
yes;Mongolia;2000;3126-3129;;Wild Horse HOLOGRAM;set;4;;8.00;WWF list;;
yes;Kyrgyzstan;2001;249-252;;Corsac Fox OVERPRINT;set;4;;8.00;WWF list;;
yes;Tuvalu;2006;1300-1303;yes;Whale;set;4;;8.00;WWF list;;
yes;Cuba;1992;3589-3592;;Bird;set;4;;8.00;WWF list;;
yes;Cuba;1992;3600-3603;;Snail;set;4;;8.00;WWF list;;
"""


@pytest.fixture
def sets(tmp_path):
    (tmp_path / "list.csv").write_text(SET_HEAD + ROWS, encoding="utf-8")
    (tmp_path / "own.csv").write_text("country;michel;perforation\n", encoding="utf-8")
    return load_sets(0.8, tmp_path / "list.csv", tmp_path / "own.csv", {}, 0.25, True)[0]


def offer(i, title, eur=1.0, shown=None, auction=False):
    return {"id": str(i), "title": title, "url": f"https://www.delcampe.net/x-{i}.html", "shown": shown or f"€{eur}", "eur": eur, "auction": auction}


def found(sets, title, eur=1.0):
    """-> [(country, year, michel, how)] for one offer; "?" in front of how: the title does not say that the set is complete."""
    return [(s.country, s.year, s.michel, "?" * (INCOMPLETE in how) + how.replace(INCOMPLETE, "")) for s, best, _ in cheapest([offer(1, title, eur)], sets, JOB, CFG, 2026)[0] for _, _, how in best]


# -- matching ------------------------------------------------------------------------------------
SL, GR, NAURU = ("Sierra Leone", 1983, "713-716"), ("Grenada", 1984, "1299-1302"), ("Nauru", 2008, "690-693")
NR = "Michel number {}"


@pytest.mark.parametrize("title, want", [
    ("Sierra Leone 1983 Mi 713-716 MNH (ZS4 SLE713-716)", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983, WWF FAUNA CHIMPANZEE: Mi 713-16, **", (*SL, NR.format("713-716"))),
    ("SIERRA LEONE - MNH - WWF - CHIMPANZEE - MI.NO.713/6 - CV = 16 €", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983 WWF Mich 713/16 MNH", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983 WWF Michel N° 713-716", (*SL, NR.format("713-716"))),
    ("Grenada 1984, WWF FISH: Mi 1299-02, **", (*GR, NR.format("1299-1302"))),                 # the hundred turns over
    ("Sierra Leone 1983 WWF Mi 813-816 MNH", None),                                            # another Michel number
    ("Sierra Leone 1983 WWF Mi 713 MNH", None),                                                # one stamp
    # other catalogues, other languages: country and year
    ("SIERRA LEONE - ANNO 1983 - WWF - SCIMPANZE - NUOVI - MNH", (*SL, "?" + TITLE)),
    ("Sierra Leone 1983 WWF Scott 590 MNH", (*SL, "?" + TITLE)),                               # Scott: 590 a-d can be four stamps
    ("Sierra Leone 1983 Yv. 512 WWF neuf **", None), ("Sierra Leone 1983 Le timbre N° 512 (YT) WWF", None),   # Yvert: one number, one stamp
    ("SIERRA LEONE 1983 WWF 4v neuf YT 512 513 514 515", (*SL, TITLE)), ("SIERRA LEONE 1983 WWF YVERT N°512A/D", (*SL, "?" + TITLE)),
    ("SIERRA LEONE 1983 WWF, YVERT 1926/29 neuf", (*SL, TITLE)),                               # no years 1926-29
    ("TK9 1983 SIERRA LEONE WWF #713-16 MICHEL 16 EURO 1SET MNH", (*SL, TITLE)),               # a price, not a number
    ("Sierra Leone 1983 WWF single MNH", None), ("1 sello WWF Sierra Leone 1983", None),
    ("Sierra Leone 1983 WWF set MNH", (*SL, TITLE)), ("Sierra Leone 1983 WWF série complète **", (*SL, TITLE)),
    ("Sierra Leone 1983 WWF Scott 590-593 MNH", (*SL, TITLE)),
    ("W.W.F. - Sierra Leone 1983 - YT 512/15 (postfris/neuf/MNH)", (*SL, TITLE)),
    ("Sierra Leone 1983 WWF SG 761/4", (*SL, TITLE)),
    ("SIERRA LEONE LE CHIMPANZE WWF NEUF** 4 VALEURS N°512/515 YVERT ET TELLIER 1983", (*SL, TITLE)),
    ("Sierra Leone 1983 Scott 1990-1993 WWF", (*SL, TITLE)),                                   # catalogue numbers are no years
    ("Sierra Leone 1983 WWF YT 512/13", None),                                                 # two stamps of four
    ("Sierra Leone 1983 WWF 2v MNH", None), ("Sierra Leone 1983 WWF 4v MNH", (*SL, TITLE)),
    ("Sierra Leone 1983 Chimpanzee MNH", (*SL, "?" + CATEGORY)),                                     # only Delcampe's category says WWF
    ("Sierra Leone WWF Chimpanzee MNH", None), ("Sierra Leone 1984 WWF MNH", None), ("Sierra Leone 1983 - 1990 WWF MNH", None),
    ("WWF Chimpanzee 1983 MNH", None), ("Guinea 1983 WWF MNH", None),
    ("Grenade 1984 WWF Poissons neufs **", (*GR, "?" + TITLE)), ("Estonie 2010 WWF neuf **", ("Estonia", 2010, "", "?" + TITLE)),
    # a row with an unsure number or none: another Michel number does not matter
    ("Nauru 2008 WWF Mi 690-693 MNH", (*NAURU, NR.format("690-693"))), ("Nauru 2008 WWF Mi 680-683 MNH", (*NAURU, TITLE)),
    ("Nauru 2008 WWF Mi 690 MNH", None),
    ("Estonia 2010 WWF Mi 660-663 MNH", ("Estonia", 2010, "", TITLE)),
    # two sets of the list from one year
    ("Falkland Islands 1991 WWF Penguin MNH", ("Falkland Islands", 1991, "538-541", "?" + TITLE)), ("Falkland Islands 1991 WWF Penguin 6v MNH", ("Falkland Islands", 1991, "538-543", TITLE)),
    ("Falkland Islands 1991 WWF Mi 538-541 MNH", ("Falkland Islands", 1991, "538-541", NR.format("538-541"))),
    # not unused, not stamps only, lots
    ("Sierra Leone 1983 WWF Mi 713-716 oblitéré", None), ("Sierra Leone 1983 WWF Mi 713-716 usati", None),
    ("Sierra Leone 1983 WWF Mi 713-716 FDC", None), ("Sierra Leone 1983 WWF Mi 713-716 neufs avec charnière", None),
    ("Sierra Leone 1983 WWF Mi 713-716 neufs sans charnière", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983 WWF Mi 713-716 mint never hinged", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983 WWF Mi 713-716 hinged", None),
    ("Sierra Leone 1983 Mi 713-716 Max Card (MAX ZE3)", None), ("Sierra Leone 1983 WWF imperf proof MNH", None),
    ("Sierra Leone 1983 WWF Chimpanzee in Swedish 6 pages", None), ("Sierra Leone 1983 WWF Mi 713-716 collection", None),
    ("Sierra Leone 1983-84 WWF neuf **", None),
    # imperforate, sheets, blocks, overprints
    ("Sierra Leone 1983 WWF non dentelé MNH", None), ("Sierra Leone 1983 WWF Mi 713-716 imperf MNH", None),
    ("Tuvalu 2006 WWF imperf MNH", ("Tuvalu", 2006, "1300-1303", "?" + TITLE)),
    ("Sierra Leone 1983 WWF M/S MNH", None), ("Sierra Leone 1983 WWF Mi 713-716 KB **", None), ("Sierra Leone 1983 WWF BF **", None),
    ("Sierra Leone 1983 713-716KL WWF", None), ("Sierra Leone 1983 WWF Mi 713-716 in block of 4 MNH", (*SL, NR.format("713-716"))),
    ("Sierra Leone 1983 WWF block of 4 MNH", (*SL, TITLE)), ("Sierra Leone 1983 WWF BLOCK OF FOUR", (*SL, TITLE)), ("Sierra Leone 1983 WWF Bloc de 4", (*SL, TITLE)),
    ("Palau 1983 WWF Whales sheetlet MNH", ("Palau", 1983, "20-23", "?" + TITLE)), ("Palau 1983 WWF Whales MNH", ("Palau", 1983, "20-23", "?" + TITLE)),
    ("Fiji 2004 WWF Tunas souvenir sheet MNH", ("Fiji", 2004, "Block 45", TITLE)), ("Fidji 2004 WWF Bloc 45 **", ("Fiji", 2004, "Block 45", NR.format("Block 45"))),
    ("Fiji 2004 WWF Tunas 4v MNH", None), ("Fiji 2004 WWF Tunas MNH", None),
    ("Mongolia 2000 WWF Horse MNH", None), ("Mongolia 2000 WWF Horse hologram MNH", ("Mongolia", 2000, "3126-3129", "?" + TITLE)),
    ("Kirghizistan 2001 WWF MNH", None), ("Kirghizistan 2001 WWF surchargé MNH", ("Kyrgyzstan", 2001, "249-252", "?" + TITLE)),
    ("Sierra Leone 1983 WWF overprint MNH", None),
    ("Cuba 1992 WWF 4v MNH", None), ("Cuba 1992 WWF Mi 3600-3603", ("Cuba", 1992, "3600-3603", NR.format("3600-3603"))),        # two different sets
])
def test_matching(sets, title, want):
    assert found(sets, title) == ([want] if want else [])


def test_price_limits(sets):
    """25 % of the list price, at least 1 EUR; no price: 5 EUR. Exchange rates differ a little: 1.5 % on top."""
    def ok(title, eur): return bool(found(sets, title, eur))
    assert ok("Sierra Leone 1983 Mi 713-716", 3.04) and not ok("Sierra Leone 1983 Mi 713-716", 3.06)            # 25 % of 12
    assert ok("Palau 1983 Mi 20-23", 1.25) and not ok("Palau 1983 Mi 20-23", 1.30)
    assert ok("Grenada 2014 Mi 6866-6869", 5.0) and not ok("Grenada 2014 Mi 6866-6869", 5.1)                    # no price in the list
    assert not ok("Sierra Leone 1983 Mi 713-716", None)                                                         # price not readable


def test_the_three_cheapest_of_each_set_cheapest_first(sets):
    pool = [offer(i, f"Sierra Leone 1983 WWF Mi 713-716 ({i})", eur) for i, eur in enumerate((2.5, 1.5, 2.0, 0.5, 3.0))]
    pool += [offer(9, "Palau 1983 WWF Mi 20-23", 1.1), offer(10, "Sierra Leone 1983 monkeys", 0.1)]
    best, why = cheapest(pool, sets, JOB, CFG, 2026)
    assert [(s.country, [o["eur"] for _, o, _ in rows], n) for s, rows, n in best] == [("Palau", [1.1], 1), ("Sierra Leone", [0.5, 1.5, 2.0], 5)]
    assert why["match"] == 7                                    # 10: WWF only by the category, not used when there are surer ones
    assert [n for _, _, n in cheapest(pool[-1:], sets, JOB, CFG, 2026)[0]] == [1]


def test_single_stamps_do_not_push_out_the_cheapest_complete_set(sets):
    """Real case: "JERSEY 1989 WWF BUTTERFLY MNH" 0.20, FROG 0.30, LIZARD 0.40: one stamp each."""
    pool = [offer(i, f"Sierra Leone 1983 WWF Chimpanzee {x} MNH", i / 10) for i, x in enumerate("abcde", 1)]
    pool += [offer(8, "Sierra Leone 1983 WWF Mi 713-716", 1.0), offer(9, "Sierra Leone 1983 WWF 4v", 2.0)]
    def places(pool): return [(p, o["id"]) for _, rows, _ in cheapest(pool, sets, JOB, CFG, 2026)[0] for p, o, _ in rows]
    assert places(pool) == [(1, "1"), (2, "2"), (3, "3"), (6, "8")]
    assert places(pool[2:]) == [(1, "3"), (2, "4"), (3, "5"), (4, "8")] and places(pool[3:]) == [(1, "4"), (2, "5"), (3, "8")]


def test_the_same_offer_twice_counts_once(sets):
    pool = [offer(1, "Sierra Leone 1983 Mi 713-716", 2.0), offer(2, "Sierra Leone 1983 Mi 713-716", 2.0), offer(3, "Sierra Leone 1983 Mi 713-716", 2.5)]
    [(_, rows, total)] = cheapest(pool, sets, JOB, CFG, 2026)[0]
    assert [o["id"] for _, o, _ in rows] == ["1", "3"] and total == 2


def test_numbers_of_other_catalogues_are_counted_not_compared():
    assert read_title("Uganda 1983 YT 316/19", 2026)[2] == 4 and read_title("Uganda 1983 Scott 1299-02", 2026)[2] == 4
    assert read_title("Uganda 1983 Scott 372", 2026)[2] is None and read_title("Uganda 1983 YT 372", 2026)[2] == 1
    years, refs, _ = read_title("Uganda 1983 N° 1990/93 Mi 361-64", 2026)
    assert years == [1983] and [(r.start, r.end) for r in refs] == [(361, 364)]


@pytest.mark.parametrize("title, country", [
    ("(TJ) W.W.F. - Oeganda 1983", "Uganda"), ("CECOSLOVACCHIA - ANNO 1989 - WWF", "Czechoslovakia"), ("UNGHERIA - ANNO 1983", "Hungary"),
    ("MNH ANTILLAS HOLANDESAS 2005 CORALES", "Netherlands Antilles"), ("MNH ANTARTIDA BRITANICA 2009 FOCAS", "British Antarctic Territory"),
    ("WWF - MALDIVE 1986", "Maldives"), ("S. Tomè 2014 WWF", "São Tomé and Príncipe"), ("Mauretania 1986 WWF", "Mauritania"),
    ("République Centrafricaine 2007 WWF", "Central African Republic"), ("Îles Salomon 2005 WWF", "Solomon Islands"),
    ("Chypre Turc 2010 WWF", "Northern Cyprus"), ("WWF - PENRHYN (Îles Cook) 2008", "Penrhyn"), ("Corea del Nord 2004 WWF", "North Korea"),
    ("2009-Vanuata-Birds-MNH", "Vanuatu"), ("1989 - Lichtenstein", "Liechtenstein"), ("1990-Montserat-Dolphin", "Montserrat")])
def test_country_names_in_other_languages(title, country):
    assert country_of_worldwide(title, [], EXCLUDED, wwf=True, delcampe=True) == {country}


def test_other_countries_stay_out_and_the_ebay_job_does_not_use_these_names():
    assert country_of_worldwide("WWF FRANCIA 1969", [], EXCLUDED, wwf=True, delcampe=True) == set()
    assert country_of_worldwide("UNGHERIA 1983 WWF", [], EXCLUDED, wwf=True) == set()
    names = json.loads((ROOT / "config" / "delcampe_countries.json").read_text(encoding="utf-8"))["names"]
    for country, words in names.items():
        for w in words:
            assert country in country_of_worldwide(f"WWF {w.rstrip('*')} 1999", [], EXCLUDED, wwf=True, delcampe=True), w


# -- prices and pages ----------------------------------------------------------------------------
@pytest.mark.parametrize("text, eur", [
    ("± US$2.14", 2.0), ("US$1,070.00", 1000.0), ("€1.50", 1.5), ("± £0.84", 1.0), ("1.50 €", 1.5), ("± US$2.14", 2.0),
    ("CA$2.00", None), ("CHF 2.00", None), ("2.00", None), ("€", None), ("", None), ("US$2.00 €", None)])
def test_price_in_eur(text, eur):
    assert price_eur(text, RATES) == eur


def block(i, title, price="&plusmn; US$2.14", kind="fixed-price"):
    t = escape(title, quote=True)
    return (f'<div id="item-{i}" data-watch-item><a class="img-link" href="https://www.delcampe.net/static/{i}_001.jpg" title="Enlarge the image"></a>'
            f'<a href="/en_GB/collectables/stamps/w-w-f/unused-stamps/some-title-1983-{i}.html" title="{t}" class="item-link" target="_blank">'
            f'<h2 class="item-title">{t}</h2></a><span class="selling-type-icon {kind}"></span>'
            f'<strong class="item-price font-xl nowrap">{price}</strong></div>')


def html_page(blocks, last=1):
    links = "".join(f'<a href="{JOB["category"]}?size=120&amp;page={n}" class="pag-number">{n}</a>' for n in range(2, last + 1))
    return "<html>" + "".join(blocks) + links + "</html>"


def test_read_page():
    [a, b] = read_page(html_page([block(11, 'Benin "Snakes" & more'), block(12, "Fiji", "&euro;1.00", "bid")]), RATES)
    assert a == {"id": "11", "title": 'Benin "Snakes" & more', "shown": "US$2.14", "eur": 2.0, "auction": False,
                 "url": "https://www.delcampe.net/en_GB/collectables/stamps/w-w-f/unused-stamps/some-title-1983-11.html"}
    assert (b["eur"], b["auction"]) == (1.0, True)


ROBOTS = "User-agent: *\nDisallow: /en_GB/collectables/search\n\nUser-agent: BadBot\nDisallow: /\n"
ECB = "<Cube time='2026-12-23'><Cube currency='USD' rate='1.07'/><Cube currency='GBP' rate='0.84'/></Cube>"


class Site:
    """Delcampe and the ECB. pages: a list of HTML pages; bad: {page: [status or exception, ...]} answered first."""
    def __init__(self, pages, bad=None, robots=ROBOTS, ecb=ECB):
        self.pages, self.bad, self.robots, self.ecb, self.asked, self.agents = pages, bad or {}, robots, ecb, [], set()

    def get(self, url, params=None, headers=None, timeout=None):
        assert timeout
        self.agents.add(headers["User-Agent"])
        status, text, name = 200, self.robots if url.endswith("/robots.txt") else self.ecb, url.rsplit("/", 1)[1]
        if params:
            assert url == delcampe.SITE + JOB["category"] and params["size"] == JOB["page_size"]
            assert params["order"] == "price_asc"
            name = params["page"]
            text = self.pages[name - 1]
        self.asked.append(name)
        if self.bad.get(name):
            status = self.bad[name].pop(0)
            if isinstance(status, Exception):
                raise status
        return type("R", (), {"status_code": status, "text": text, "url": url})()

    def post(self, *a, **k):
        raise AssertionError("no eBay token for this job")


TWO = [html_page([block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH"), block(2, "Fiji")], 2), html_page([block(2, "Fiji"), block(3, "Togo")], 2)]


def test_reads_every_page_slowly_under_its_own_name(monkeypatch):
    pauses = []
    monkeypatch.setattr(delcampe.time, "sleep", pauses.append)
    site = Site(TWO)
    got = read_category(JOB, 99, site)
    assert site.asked == ["robots.txt", "eurofxref-daily.xml", 1, 2] and pauses == [5, 5]
    assert (list(got["offers"]), got["read"], got["up_to"], got["error"]) == (["1", "2", "3"], 2, None, None)
    assert site.agents == {delcampe.USER_AGENT} and "Mozilla" not in delcampe.USER_AGENT and "stamp-scanner" in delcampe.USER_AGENT


@pytest.mark.parametrize("status", [401, 403, 429])
def test_stops_at_once_when_delcampe_says_no(status):
    site = Site(TWO, {2: [status]})
    got = read_category(JOB, 99, site)
    assert site.asked[2:] == [1, 2] and got["error"] == f"Delcampe: HTTP {status}; 1 page(s) read" and list(got["offers"]) == ["1", "2"] and got["up_to"] == 2.0


def test_a_network_or_server_error_is_tried_once_more():
    for problem in (503, requests.ConnectionError("x")):
        site = Site(TWO, {2: [problem]})
        assert read_category(JOB, 99, site)["error"] is None and site.asked[2:] == [1, 2, 2]
    site = Site(TWO, {1: [503, 503]})
    assert read_category(JOB, 99, site)["error"] == "Delcampe: HTTP 503; 0 page(s) read" and site.asked[2:] == [1, 1]


def test_stops_above_the_highest_max_price():
    pages = [html_page([block(i, "Fiji", f"&euro;{i}.00"), block(i + 50, "Fiji", f"&euro;{i}.90")], 9) for i in range(1, 10)]
    site = Site(pages)
    got = read_category(JOB, 3.5, site)
    assert site.asked[2:] == [1, 2, 3, 4] and got["up_to"] is None and got["error"] is None        # page 4 starts at 4.00


def test_the_job_reads_up_to_the_highest_max_price_of_the_list():
    site = Site([html_page([block(i, "Fiji", f"&euro;{e}")], 5) for i, e in enumerate(("2.00", "3.00", "5.05", "5.08", "9.00"), 1)])
    run(site)
    assert site.asked[2:] == [1, 2, 3, 4]                                            # 5 EUR for sets without a price, + 1.5 %


def test_more_offers_than_delcampe_shows_is_said_but_is_no_error(monkeypatch):
    monkeypatch.setattr(delcampe, "SHOWN", 2 * JOB["page_size"])
    site = Site([html_page([block(i, "Sierra Leone 1983 WWF Mi 713-716", f"&euro;{i}.00")], 5) for i in range(1, 6)])
    got = read_category(JOB, 99, site)
    assert site.asked[2:] == [1, 2] and (got["up_to"], got["error"]) == (2.0, None)
    code, [(_, html)] = run(Site(site.pages))
    assert code == 0 and "NOT COMPLETE: only the offers up to 2.00 € could be read." in html
    site = Site([html_page([block(9, "Sierra Leone 1983 WWF Mi 713-716"), block(i, "Fiji", f"&euro;5.0{i}")], 5) for i in (1, 2, 3)])
    assert "NOT COMPLETE" not in run(site)[1][0][1]                                  # up to 5.02, the highest max price is 5.00


def test_stops_when_robots_txt_forbids_it():
    site = Site(TWO, robots="User-agent: *\nDisallow: /en_GB/collectables/stamps/\n")
    assert "robots.txt no longer allows" in read_category(JOB, 99, site)["error"] and site.asked == ["robots.txt"]


def test_unreadable_pages_are_an_error_not_an_empty_result(monkeypatch):
    def error(site, job=JOB): return read_category(job, 99, site)["error"]
    assert "a page without offers" in error(Site(["<html>Are you a robot?</html>"]))
    assert "prices not readable: XYZ 5.00" in error(Site([html_page([block(1, "Fiji", "XYZ 5.00")])]))
    assert "no exchange rates" in error(Site(TWO, ecb="<html></html>")) and "no exchange rates" in error(Site(TWO, {"eurofxref-daily.xml": [404]}))
    moved = Site(TWO)
    get = moved.get
    monkeypatch.setattr(moved, "get", lambda url, **k: (r := get(url, **k), setattr(r, "url", "https://www.delcampe.net/en_GB/"))[0])
    assert "a page without offers" in error(moved)


# -- the whole run -------------------------------------------------------------------------------
NOW = datetime(2026, 12, 23, 10, 25, tzinfo=timezone.utc)


def run(site, now=NOW, ok=True, **more):
    mails = []
    code = scan.main(now=now, env={"FORCE_RUN": "1", "JOB": "wwf_delcampe", "EBAY_CLIENT_ID": "I", "EBAY_CLIENT_SECRET": "S", **more}, session=site, sender=lambda s, h, c: mails.append((s, h)) or ok)
    return code, mails


def sierra(*rows):
    return Site([html_page([block(i, f"Sierra Leone 1983 WWF Mi 713-716 MNH no {i}", f"&plusmn; US${usd}", kind) for i, usd, kind in rows])])


def test_whole_run_sends_only_new_offers():
    a, b, c, d = (1, "1.07", "fixed-price"), (2, "2.14", "bid"), (3, "2.68", "fixed-price"), (4, "3.00", "fixed-price")
    code, [(subject, html)] = run(sierra(d, b, a, c))
    assert code == 0 and subject == "[STAMPS] WWF sets on Delcampe: 3 new match(es)"
    assert html.index("no 1</a>") < html.index("no 2</a>") < html.index("no 3</a>") and "no 4</a>" not in html
    assert "Sierra Leone 1983 · 713-716 · Chimpanzee · WWF list price 12.00 € · max 3.00 €" in html
    assert "no. 1 of 4 by price · found by Michel number 713-716" in html and "Auction, price now · US$2.14" in html
    assert "delcampe.net, run 23.12.2026 11:25" in html and "Shipping is not included." in html and "ends" not in html and "ebay" not in html
    assert run(sierra(a, b, c, d))[1] == []                                          # nothing new
    code, [(_, html)] = run(sierra(b, c, d))                                         # 1 is sold: 4 moves up
    assert "no 4</a>" in html and "no 2</a>" not in html and "no. 3 of 3 by price" in html
    rec = state.load_runs(state.RUNS_F)["jobs"]["wwf_delcampe"]["runs"][0]
    assert (rec["status"], rec["entries"], rec["checked"], rec["matches"]) == ("ok", 1, 3, 1)


def test_send_again_sends_everything_once_more_and_keeps_the_memory():
    a, b = (1, "1.07", "fixed-price"), (2, "2.14", "bid")
    run(sierra(a, b))
    before = state.load_sent()["wwf_delcampe"]
    assert len(before) == 2 and run(sierra(a, b), SEND_AGAIN="0")[1] == []
    [(subject, html)] = run(sierra(a), SEND_AGAIN="1")[1]
    assert "1 new match(es)" in subject and "no 1</a>" in html and "Everything again, also offers e-mailed before. New offers" in html
    assert state.load_sent()["wwf_delcampe"] == before                               # 2 is not forgotten
    assert run(sierra(a, b))[1] == []


def test_send_again_is_only_for_delcampe(monkeypatch):
    asked = []
    monkeypatch.setattr(scan, "get_token", lambda *a: "T")
    monkeypatch.setattr(scan, "run_job", lambda job, *a, again=False: asked.append((job["name"], again)) or {"status": "ok", "health": []})
    scan.main(now=NOW, env={"FORCE_RUN": "1", "JOB": "wwf,wwf_delcampe", "SEND_AGAIN": "1"}, sender=lambda *a: True)
    assert asked == [("wwf", False), ("wwf_delcampe", True)]


def test_a_failed_email_is_sent_again():
    a = (1, "1.07", "fixed-price")
    assert run(sierra(a), ok=False)[0] == 1 and len(run(sierra(a))[1]) == 1


def test_an_offer_that_stays_online_is_never_new_again():
    a = (1, "1.07", "fixed-price")
    run(sierra(a))
    for days in range(100, 401, 100):                                               # keep_sent_days is 120
        assert run(sierra(a), NOW + timedelta(days=days))[1] == []
    assert run(Site([html_page([block(9, "Togo")])]), NOW + timedelta(days=600))[1] == []
    assert state.load_sent(state.SENT_F)["wwf_delcampe"] == {}                       # sold long ago: forgotten


def test_a_blocked_run_says_so_and_warns_after_two_runs():
    def blocked(): return Site([html_page([block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH")], 2), ""], {2: [403]})
    code, [(_, html)] = run(blocked())
    assert code == 1 and "NOT COMPLETE: only the offers up to 2.00 € could be read." in html
    code, [(subject, html)] = run(blocked())
    assert "HEALTH" in subject and "WWF sets on Delcampe: Delcampe: HTTP 403; 1 page(s) read" in html
    assert state.load_runs(state.RUNS_F)["jobs"]["wwf_delcampe"]["runs"][0]["status"] == "error"
    assert "ebay" not in json.dumps(health.load_json(health.HEALTH_F, {})).lower()


def test_delcampe_is_only_read_when_the_job_is_named(monkeypatch):
    ran = []
    monkeypatch.setattr(scan, "get_token", lambda *a: "T")
    monkeypatch.setattr(scan, "run_job", lambda job, *a, **k: ran.append(job["name"]) or {"status": "ok", "health": []})
    scan.main(now=NOW, env={"FORCE_RUN": "1"}, sender=lambda *a: True)
    assert "wwf" in ran and "wwf_delcampe" not in ran


def test_a_set_without_a_price_shows_the_michel_price_it_needs(tmp_path, monkeypatch, sets):
    site = Site([html_page([block(1, "Grenada 2014 WWF Mi 6866-6869 MNH", "&euro;4.00")])])
    result = offers_job(dict(JOB, list=str(tmp_path / "list.csv")), CFG, {}, site, 2026)
    [m] = result["matches"]
    assert m["theme"].endswith("no price in your list: up to 5.00 €") and m["hits"][1] == "good if Michel is 16.00 € or more"
    assert "Nauru 2008 · 690-693? · Frigate Bird" in offers.set_name(next(s for s in sets if s.country == "Nauru"), JOB)


def test_the_ebay_email_still_says_ebay_and_the_end():
    row = {"item_id": "1", "title": "t", "price": 1.0, "theme": None, "buying": "-", "end": "2026-12-25T18:00:00Z", "url": "u", "hits": []}
    html = matches_html("x", [row], "now", "")
    assert "ebay.at, run now" in html and "ends<br>25.12.2026 19:00" in html


def test_sent_dates_are_dates():
    run(sierra((1, "1.07", "fixed-price")))
    assert state.load_sent(state.SENT_F)["wwf_delcampe"] == {"1": date(2026, 12, 23).isoformat()}
