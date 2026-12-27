"""Job "football_delcampe": the football list on Delcampe. Same run as olympic_delcampe (tested there), other categories and football titles.
Titles are in the style of real offers of 26 Dec 2026."""

import json
from datetime import datetime, timedelta, timezone
from functools import partial
from types import SimpleNamespace

import pytest

import scan
from conftest import ROOT, SET_HEAD
from sslib import delcampe_football as football, delcampe_olympic as olympic, state
from sslib.countries import country_of_worldwide
from sslib.football_titles import AMERICA, EURO, WORLD, kind_of, names_fit, own_number, season_end
from sslib.offers import INCOMPLETE, OWN, Words, find
from sslib.setlist import load_sets, sets_job
from sslib.theme import compile_rules
from test_delcampe import ECB, ROBOTS, block, html_page
from test_delcampe_seller import BOX, EMPTY, PAGE

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = olympic.full_job(next(j for j in CFG["jobs"] if j["name"] == "football_delcampe"), CFG)
EXCLUDED = compile_rules(CFG).countries
ROWS = """yes;Cuba;1990;3350-3355;;World Cup Italy;set;6;;8.00;;;
yes;Albania;1970;1418A-1424A;;World Cup Mexico;set;7;;8.00;;;
yes;Albania;1970;1418B-1424B;yes;World Cup Mexico;set;7;;20.00;;;
yes;Ajman;1970;525A-530A;;World Cup Mexico (I);set;6;;8.00;;;
yes;Ajman;1970;525B-530B;yes;World Cup Mexico (I);set;6;;12.00;;;
yes;Ajman;1969;462A;;AC Milan;single;1;;8.00;;;
yes;Ajman;1969;Block 84A;;German football;block;1;;8.00;;;
yes;Ajman;1970;A 540-B 540;;World Cup Mexico;set;2;;8.00;;;
yes;Colombia;1998;2086;;World Cup France;single;1;;8.00;;;
yes;Italy;1980;1700-1701;;European Championship;set;2;;8.00;;;
yes;Italy;2015;3800;;Juventus champion 2014/15;single;1;;8.00;;;
yes;Italy;2015;3850;;Valentino Mazzola;single;1;;8.00;;;
yes;Croatia;1998;461;;World Cup France;single;1;;8.00;;;
yes;Croatia;1998;470;;Football;single;1;;8.00;;;
yes;Argentina;1978;1339-1343;;World Cup Argentina;set;5;;55.00;;;
yes;Yugoslavia;1970;1959-1960;;World Cup Mexico;set;2;;8.00;;;
yes;Yemen (North);1970;1088-1096;;World Cup Mexico (I);set;9;;12.00;;;
yes;Yemen (Republic);2010;406-409;;World Cup South Africa;set;4;;4.00;;;
"""
CUPS = ["soccer-world-cup/1966-england", "soccer-world-cup/1970-mexico", "soccer-world-cup/1974-west-germany", "soccer-world-cup/1978-argentina", "soccer-world-cup/1982-spain",
        "soccer-world-cup/1998-france", "soccer/world-cup/2026-united-states-canada-mexico"]
GENERAL = ["soccer/famous-clubs", "soccer/soccer-theme/other-unclassified", "soccer/uefa-european-championship", "soccer/world-cup/other-unclassified"]
NOT_READ = ["soccer/used-stamps", "soccer/soccer-theme", "soccer/soccer-theme/covers-documents", "soccer/world-cup"]
NOW = datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
STAMPS = "/en_GB/collectables/stamps/"
ALBANIA = "Albania 1970 Mi 1418A-1424A MNH"


class Site:
    """Delcampe with one page for each category: {category: [blocks]}."""
    def __init__(self, offers=None, categories=(*reversed(CUPS), *GENERAL, *NOT_READ)):
        self.offers, self.categories, self.read = offers or {}, categories, []

    def get(self, url, params=None, headers=None, timeout=None):
        def answer(text): return SimpleNamespace(status_code=200, text=text, url=url)
        if url.endswith("/robots.txt"):
            return answer(ROBOTS)
        if "ecb" in url:
            return answer(ECB)
        if url.endswith("/stamps/soccer/"):
            return answer("".join(f'<a href="{STAMPS}{c}/">x</a><a href="{STAMPS}{c}/search">y</a>' for c in self.categories) + f'<a href="{STAMPS}topics/">z</a>')
        if not params:
            return answer(PAGE)
        name = url.split("/stamps/")[1].strip("/")
        self.read.append((name, params.get("seller_ids[]") or params.get("started_days", 0)))
        blocks = self.offers.get(name, [])
        return answer((html_page(blocks) if blocks else EMPTY) + (BOX if "seller_ids[]" in params else "") + f'<input name="started_days" value="{params.get("started_days", "")}" />')


def item(i, category, title, price="&euro;1.00"):
    return block(i, title, price).replace("/w-w-f/unused-stamps/", f"/{category}/")


@pytest.fixture(autouse=True)
def football_list(tmp_path):
    path = tmp_path / "fixed_lists" / "football_delcampe.csv"
    path.write_text(SET_HEAD + ROWS, encoding="utf-8")
    return path


def run(site, years="", now=NOW, **env):
    mails = []
    code = scan.main(now=now, env={"FORCE_RUN": "1", "JOB": "football_delcampe", "YEARS": years, **env}, session=site,
                     sender=lambda s, h, c: mails.append((s, h)) or True)
    return code, mails


# -- what is read --------------------------------------------------------------------------------
def test_years_choose_the_world_cups_the_other_categories_are_always_read():
    site = Site({"soccer-world-cup/1970-mexico": [item(1, "soccer-world-cup/1970-mexico", ALBANIA)], "soccer/famous-clubs": [item(2, "soccer/famous-clubs", "Italia 1980 Mi 1700-1701 MNH")]})
    code, [(subject, html)] = run(site, "1970")
    assert [c for c, _ in site.read] == ["soccer-world-cup/1970-mexico", "soccer-world-cup/1974-west-germany", *GENERAL]       # 1969 to 1974
    assert code == 0 and subject == "[STAMPS] Football sets on Delcampe (1970): 1 new match(es)"
    assert "-1.html" in html and "-2.html" not in html and "Olympic" not in html
    site = Site()
    run(site, "1955")                                                                    # no set of the list
    assert site.read == []


def test_everything_reads_only_what_is_new():
    run(Site(), "1966-1980")
    assert football.READ_F.exists() and not olympic.READ_F.exists()
    site = Site()
    run(site, "", NOW + timedelta(days=3))
    days = dict(site.read)
    assert list(days) == CUPS + GENERAL
    assert days["soccer-world-cup/1974-west-germany"] == 4 and days["soccer-world-cup/1998-france"] == 0
    assert {days[g] for g in GENERAL} == {0}                                             # read before, but only for 1966-1980
    again = Site()
    code, _ = run(again, "", NOW + timedelta(days=4))
    assert code == 0 and {d for _, d in again.read} == {2}


def test_no_categories_is_an_error():
    assert run(Site(categories=[]))[0] == 1
    assert "no football categories" in state.load_runs(state.RUNS_F)["jobs"]["football_delcampe"]["runs"][0]["error"]


def test_never_over_the_email_limit(monkeypatch):
    c, asked = "soccer-world-cup/1978-argentina", []
    read = olympic.read_category
    monkeypatch.setattr(olympic, "read_category", lambda job, limit, *a, **k: asked.append(round(limit / 1.015, 2)) or read(job, limit, *a, **k))
    offers = {c: [item(1, c, "Argentina 1978 Mi 1339-1343 MNH", "&euro;5.90"), item(2, c, "Argentina 1978 Mi. 1339-1343 MNH", "&euro;6.50")]}      # 25 % = 13.75
    [(_, html)] = run(Site(offers), "1978")[1]
    assert "-1.html" in html and "-2.html" not in html and "Michel price 55.00 € · max 6.00 €" in html and set(asked) == {6.0}


def test_one_seller():
    c = "soccer-world-cup/1978-argentina"
    offers = {"soccer/search": [item(1, c, "Argentina 1978 Mi 1339-1343 MNH", "&euro;9.00"), item(2, c, "Ajman 1970 World Cup MNH")]}
    site = Site(offers)
    code, [(subject, html)] = run(site, SELLER="hanmart")
    assert code == 0 and subject == "[STAMPS] Football sets from hanmart on Delcampe: 1 offer(s)" and html.count("OVER YOUR LIMIT") == 1
    assert site.read == [("soccer/search", "107594")] and not football.READ_F.exists()
    assert run(Site(offers), "1998", SELLER="hanmart")[1][0][0] == "[STAMPS] Football sets from hanmart on Delcampe (1998-1998): 0 offer(s)"


# -- which set -----------------------------------------------------------------------------------
NR, COUNTRY = "Michel number {}", "country + year"
MEX, FRA, ALL = "soccer-world-cup/1970-mexico", "soccer-world-cup/1998-france", "soccer/other-unclassified"


@pytest.mark.parametrize("category, title, michel, how", [
    # the host is not the country of the stamp
    ("soccer-world-cup/1990-italy", "World Cup Italy 1990 Cuba 6v MNH", "3350-3355", COUNTRY), ("soccer-world-cup/1990-italy", "Mondiali di calcio Italia 1990 Cuba 6v MNH", "3350-3355", COUNTRY),
    ("soccer-world-cup/1990-italy", "Coupe du monde de football Italie 1990 - Cuba 6v MNH", "3350-3355", COUNTRY),
    ("soccer/uefa-european-championship", "Italia 1980 Europei di calcio serie MNH", "1700-1701", COUNTRY),
    (FRA, "Colombia 1998 World Cup MNH", "2086", COUNTRY),
    # these countries: only with the number of the set
    (MEX, "Ajman 1970 World Cup 6v MNH", None, "no number"), (MEX, "Ajman - 2624/ N°525/530 A world cup 1970 soccer ** MNH", "525A-530A", "number"),
    (MEX, "Ajman - 2624/ N°525/530 B world cup 1970 ** MNH Non dentelé imperf", "525B-530B", "number"), (MEX, "Ajman 1970 Mi 525A-530A MNH", "525A-530A", NR),
    (MEX, "Ajman 1970 N°525/530 A YT world cup MNH", None, "no number"), (MEX, "Ajman 1970 Mi 531A-536A world cup MNH", None, "no number"),
    (MEX, "Ajman N°525/530 A world cup MNH", None, "no number"),                          # no year
    (ALL, "Ajman - 4526b/ Bloc N°84 A german team 1969 soccer ** MNH", "Block 84A", "number"),
    (MEX, "Yemen 1970 World Cup 9v MNH", None, "not a set"), (MEX, "1970 Yemen YAR 1088-1096 World Cup in Mexico MNH", "1088-1096", "number"),
    ("soccer-world-cup/2010-south-africa", "Yemen 2010 World Cup 4v MNH", "406-409", COUNTRY),
    # the number without "Michel", other countries
    (FRA, "Croatia 1998 Mi 462 N°461 MNH", None, "not a set"), (FRA, "Croatia 2010 N°461 MNH", None, "not a set"),
    (MEX, "Albania 1970 1418-24 World Cup MNH", "1418A-1424A", "number"), (MEX, "Albania 1970 World Cup 7v MNH", "1418A-1424A", COUNTRY),
    (MEX, "Albania 1970 1425-1431 World Cup MNH", "1418A-1424A", COUNTRY + "?"),
    # a club or person needs the name, a season is one year
    (ALL, "Italia 2015 Juventus campione d'Italia 2014/15 MNH", "3800", COUNTRY), (ALL, "Italia Juventus campione 2014/2015 MNH", "3800", COUNTRY),
    (ALL, "Italia 2015 calcio Mazzola MNH", "3850", COUNTRY), (ALL, "Italia 2015 calcio Palermo MNH", None, ""), (ALL, "Italia 2014-15 calcio Juventus MNH", None, "lot"),
    # the title, else the category tells the kind
    (FRA, "Croatia 1998 football MNH", "461", COUNTRY), (ALL, "Croatia 1998 World Cup MNH", "461", COUNTRY), ("soccer/famous-clubs", "Croatia 1998 football MNH", "470", COUNTRY),
    (ALL, "Croatia 1998 football MNH", None, "more than one"), ("soccer/uefa-european-championship", "Italia 2015 Juventus MNH", "3800", COUNTRY),
    (MEX, "Yougoslavie 1970 World Cup 2v obliteré", None, "used"), (MEX, "Yougoslavie 1970 World Cup 2v MNH", "1959-1960", COUNTRY),
    (ALL, "Italia - 2015. Juventus Campione 2014/15. Viaggiato", None, "used"), (ALL, "Italia 2015 Juventus prospectus", None, "not stamps"),
    (FRA, "Croatia Zagreb 1998 / Soccer Football / World Championship France 1998", None, "not stamps"), (FRA, "Croatia, football, World Championship 1998, qualifying match", None, "not stamps"),
    (MEX, "Yougoslavie 1970 World Cup 2v MNH carte maximum", None, "not stamps"), (MEX, "Yougoslavie 1970 World Cup 2v Vignette", None, "not stamps"),
])
def test_which_set(football_list, category, title, michel, how):
    by_country = {}
    for s in olympic.sets_of(dict(JOB, list=str(football_list)), (0, 9999)):
        by_country.setdefault(s.country, []).append(s)
    offer = {"title": title, "url": f"https://www.delcampe.net{STAMPS}{category}/x-1.html"}
    s, found = find(title, by_country, Words(JOB, CFG), 2026, partial(football.narrow_games, offer))
    assert (s and s.michel) == michel, found
    if how == "number":
        assert found == OWN.format(michel)
    elif how.startswith(COUNTRY):
        assert found.startswith(COUNTRY) and (not how.endswith("?") or INCOMPLETE in found)
    else:
        assert how.format(michel) in found


def test_the_category_is_used_in_whole_runs():
    offers = {c: [item(i, c, f"Croatia 1998 football {i} MNH")] for i, c in ((1, FRA), (2, ALL.replace("soccer/", "soccer/soccer-theme/")))}
    [(_, html)] = run(Site(offers), "1998")[1]
    assert "Croatia 1998 · 461" in html and "-1.html" in html and "-2.html" not in html
    [(_, html)] = run(Site({"soccer/search": offers[FRA]}), SELLER="hanmart")[1]
    assert "Croatia 1998 · 461" in html


def test_its_own_memory():
    source = (ROOT / "scripts" / "sslib" / "delcampe_football.py").read_text(encoding="utf-8")
    assert 'READ_F = DOCS_DATA_DIR / "football_delcampe.json"' in source


def test_two_sets_with_their_number_in_the_title(football_list):
    sets = {c: [s for s in olympic.sets_of(dict(JOB, list=str(football_list)), (0, 9999)) if s.country == c] for c in ("Croatia",)}
    assert find("Croatia 1998 N°461 N°470 MNH", sets, Words(JOB, CFG), 2026)[1] == "more than one set"


def listed(michel, block=False, variant="", imperf=False):
    a, _, b = michel.partition("-")
    return SimpleNamespace(ranges=((int(a), int(b or a)),), block=block, variant=variant, imperf=imperf)


@pytest.mark.parametrize("title, s, yes", [
    ("525/530", listed("525-530"), True), ("525-30", listed("525-530"), True), ("525/0", listed("525-530"), False), ("525 à 530", listed("525-530"), True), ("525-531", listed("525-530"), False),
    ("1525-530", listed("525-530"), False), ("525-530/B12", listed("525-530"), True), ("525-530-535", listed("525-530"), False), ("525-530KLx3", listed("525-530"), False),
    ("SG 525-530", listed("525-530"), False), ("BF 525-530", listed("525-530"), False), ("1960-1966", listed("1960-1966"), False), ("1088-1096", listed("1088-1096"), True),
    ("525-530 B", listed("525-530", variant="a"), False), ("525-530 A", listed("525-530", variant="a"), True), ("525-530", listed("525-530", variant="b", imperf=True), False),
    ("537", listed("537"), False), ("N°537", listed("537"), True), ("#537", listed("537"), True), ("N° 537-540", listed("537"), False), ("N°5370", listed("537"), False),
    ("462A", listed("462", variant="a"), True), ("462A-465A", listed("462", variant="a"), False), ("460-462A", listed("462", variant="a"), False),
    ("Bloc N°84", listed("84", True), True), ("B84", listed("84", True), True), ("N°84", listed("84", True), False), ("Bloc 184", listed("84", True), False), ("Bloc 84", listed("84"), False),
    ("Block 1970", listed("1970", True), True)])
def test_the_number_without_the_word_michel(title, s, yes):
    assert own_number(f"Ajman 1970 {title} MNH", s, False) is yes


@pytest.mark.parametrize("title, kind", [
    ("World Cup winner Brazil", WORLD), ("FIFA World Championship 1970", WORLD), ("Coupe du monde 1998", WORLD), ("Fußball-WM 2006", WORLD), ("Mondiali 1990", WORLD), ("Copa del Mundo", WORLD), ("Campionati mondiali", WORLD),
    ("European Football Championship", EURO), ("Euro 2008", EURO), ("EURO '96", EURO), ("Championnat d'Europe", EURO), ("Fussball EM", EURO), ("5 euro 2008", ""), ("Cote 25 euro", ""),
    ("Red Star Belgrade, European Cup winner 1991", ""), ("Copa America", AMERICA), ("Copa América 2011", AMERICA), ("Football", ""), ("World Cup 2006 / Euro 2008", None)])
def test_kind(title, kind):
    assert kind_of(title) == kind


def test_an_offer_of_two_cups_or_of_no_kind_is_not_narrowed_by_the_cup():
    pool = [SimpleNamespace(title=t) for t in ("World Cup", "European Championship", "Football")]
    def pick(title, category="x"): return [s.title for s in football.narrow_games({"title": title, "url": f"{STAMPS}{category}/x-1.html"}, pool)]
    assert pick("World Cup 2006 and Euro 2008") == pick("football") == ["World Cup", "European Championship", "Football"]
    assert pick("Euro 2008", "soccer-world-cup/2006-germany") == pick("football", "soccer/uefa-european-championship") == ["European Championship"]
    assert pick("football", "soccer/world-cup/other-unclassified") == pick("football", "soccer-world-cup/2006-germany") == ["World Cup"]
    assert pick("football", "soccer/famous-clubs") == ["Football"]
    assert pick("football", "soccer/soccer-american-cup") == pick("Copa America") == []                    # not a set without a name


def test_a_club_named_in_the_title_wins():
    pool = [SimpleNamespace(title=t) for t in ("Juventus champion 2017/18", "125 years Genoa Cricket and Football Club", "Football", "World Cup")]
    def pick(title, category): return [s.title for s in football.narrow_games({"title": title, "url": f"{STAMPS}{category}/x-1.html"}, pool)]
    assert pick("Genoa F.C.", ALL) == pick("Genoa F.C.", "soccer/famous-clubs") == ["125 years Genoa Cricket and Football Club"]
    assert pick("Genoa F.C.", "soccer/uefa-european-championship") == ["125 years Genoa Cricket and Football Club"]
    assert pick("Genoa F.C. World Cup 2006, Euro 2008", ALL) == ["125 years Genoa Cricket and Football Club", "Football", "World Cup"]


def test_a_champion_of_a_country_is_no_cup():
    pool = [SimpleNamespace(title="40 years World Cup 1982")]
    def pick(title): return football.narrow_games({"title": title, "url": f"{STAMPS}soccer-world-cup/2022-qatar/x-1.html"}, pool)
    assert pick("Italie 2022 AC MILAN Champion d'Italie") == [] and pick("Italia 2022 calcio") == pick("Italia 2022 World Champion 1982") == pool
    assert pick("Italia 2022 football championship") == pool


def test_names_and_seasons():
    assert names_fit("FC Internazionale Milano", "Inter campione") and names_fit("Football", "x") and names_fit("Bert Trautmann", "TRAUTMANN 2020")
    assert not names_fit("Cagliari Calcio", "calcio Palermo") and names_fit("Independiente Medellin", "Independiente Medellín")
    assert season_end("Inter campione 2020/21") == "Inter campione 2021" and season_end("scudetto 1999/2000") == "scudetto 2000"
    assert season_end("champions 1950-1970") == "champions 1950-1970" and season_end("Juventus 2014/15") == "Juventus 2014/15"


def test_used_in_another_spelling_of_the_other_delcampe_jobs():
    wwf = next(j for j in CFG["jobs"] if j["name"] == "wwf_delcampe")
    w = Words(wwf, CFG)
    assert all(w.hinged.search(f"Cuba 1992 WWF {x}") for x in ("obliteré", "viaggiata", "obliteration", "oblitérés", "oblitére", "oblitere")) and not w.football and not w.number_only


# -- names, eBay, project ------------------------------------------------------------------------
def test_every_country_of_the_list_is_found_by_its_name():
    """Bug until 26 Dec 2026: "Colombia" was missing in config/football_countries.json."""
    for s in load_sets(0.8, ROOT / JOB["list"])[0]:
        name = s.country.replace("Yemen (North)", "North Yemen").split(" (")[0]
        for how in ({}, {"wwf": True, "delcampe": True, "hosts": True}):
            assert s.country in country_of_worldwide(f"{name} {s.year} football MNH", [], EXCLUDED, **how), (s.country, how)


def test_hosts_only_when_asked():
    title = "World Cup Italy 1990 Cuba"
    assert country_of_worldwide(title, [], EXCLUDED) == country_of_worldwide(title, [], EXCLUDED, wwf=True, hosts=True) == {"Cuba"}
    assert country_of_worldwide(title, [], EXCLUDED, wwf=True) == {"Italy"}


@pytest.mark.parametrize("title, country", [
    ("1978 Argentina World Cup, Kenya Sc113-6", "Kenya"), ("1978 Argentina World Cup MNH", "Argentina"), ("1974 Germany WM Albania", "Albania"), ("2006 Croatia World Cup Germany", "Croatia"),
    ("Andorra -Franc 1982 Copa futbol", "Andorra (French)"), ("KAZAJSTAN 2002 COPA DEL MUNDO DE FUTBOL. COREA DEL SUR Y JAPON-02", "Kazakhstan")])
def test_countries_in_real_titles(title, country):
    assert country_of_worldwide(title, [], EXCLUDED, wwf=True, delcampe=True, hosts=True) == {country}


def test_the_ebay_football_job_searches_everything_once_more(tmp_path):
    ebay = next(j for j in CFG["jobs"] if j["name"] == "football")
    old = {k: v for k, v in ebay.items() if k != "full_search"}
    [key] = sets_job(old, [])[2]
    job, _, [new] = sets_job(ebay, [key])
    assert "Colombia" in ebay["full_search"] and job["searches"][0]["first"] and not sets_job(ebay, [new])[0]["searches"][0]["first"]


def test_only_when_named_and_without_ebay(monkeypatch):
    ran = []
    monkeypatch.setattr(scan, "get_token", lambda *a: ran.append("token") or "T")
    monkeypatch.setattr(scan, "run_job", lambda job, *a, **k: ran.append(job["name"]) or {"status": "ok", "health": []})
    scan.main(now=NOW, env={"FORCE_RUN": "1", "JOB": "football_delcampe"}, sender=lambda *a: True)
    assert ran == ["football_delcampe"]
    scan.main(now=NOW, env={"FORCE_RUN": "1"}, sender=lambda *a: True)
    assert ran.count("football_delcampe") == 1 and "football" in ran


def test_config_and_workflow():
    ebay = next(j for j in CFG["jobs"] if j["name"] == "football")
    assert all(JOB[k] == ebay[k] for k in ("list", "nominal_share", "shop_shares", "unpriced_max_eur", "email_max_eur"))
    assert (JOB["pause_seconds"], JOB["max_minutes"], JOB["per_set"], JOB["per_unsure"]) == (5, 100, 3, 1) and "Carte maximum" in JOB["exclude_words"]
    assert JOB["number_only"] == ["Ajman", "Ajman-Manama", "Yemen (North)"]
    folder = ROOT / ".github" / "workflows"
    wf, other = ((folder / f"scan_{n}_delcampe.yml").read_text(encoding="utf-8") for n in ("football", "olympic"))
    assert wf.split("jobs:")[1] == other.split("jobs:")[1].replace("olympic_delcampe", "football_delcampe").replace("(Olympics)", "(football)")
    assert "JOB:                football_delcampe\n" in wf and "schedule:" not in wf and "cron:" not in wf and "EBAY" not in wf and "(on request)" in wf
    assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf and all(f"      {x}:\n" in wf for x in ("years", "seller", "send_again"))
