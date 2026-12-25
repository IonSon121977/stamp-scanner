"""Job "olympic_delcampe": the Olympic list on Delcampe, by years, for one seller, or everything that was not read before."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import scan
from conftest import ROOT
from sslib import delcampe, delcampe_olympic as olympic, state
from sslib.offers import Words, find
from test_delcampe import ECB, ROBOTS, block, html_page
from test_delcampe_seller import BOX, EMPTY, PAGE

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = olympic.full_job(next(j for j in CFG["jobs"] if j["name"] == "olympic_delcampe"), CFG)
HEAD = "wanted;country;year;michel;imperforate;title;type;stamps;nominal_eur;michel_price;price_from;max_price;check\n"
ROWS = ("yes;Monaco;1948;339-347;;Olympic Games London;set;9;;30.00;;;\n", "yes;Austria;1952;969;;Olympic Games Helsinki;single;1;;10.00;;;\n",
        "yes;Yugoslavia;1984;2025-2028;;Winter Olympics Sarajevo;set;4;;8.00;;;\n", "yes;Yugoslavia;1984;2048-2051;;Olympic Games Los Angeles;set;4;;8.00;;;\n",
        "yes;Hungary;1960;1686A-1696A;;Olympic Games Rome;set;11;;8.00;;;\n", "yes;Hungary;1960;1686B-1696B;yes;Olympic Games Rome;set;11;;80.00;;;\n",
        "yes;Poland;1960;1166B-1173B;yes;Olympic Games Rome;set;8;;80.00;;;\n", "yes;Greece;1984;1554-1558;;medal winners;set;5;;8.00;;;\n")
GAMES = ["summer-1948-london", "winter-1948-st-moritz", "summer-1952-helsinki", "summer-1960-rome", "summer-1984-los-angeles", "winter-1984-sarajevo", "other-unclassified"]
NOW = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
MONACO = "Monaco 1948 Mi 339-347 MNH"


class Site:
    """Delcampe with one page for each Games: {games: [blocks]}. A page tells its filters, like the real one."""
    def __init__(self, offers=None, bad=None, games=GAMES, filters=True):
        self.offers, self.bad, self.games, self.filters, self.read, self.urls = offers or {}, bad or {}, games, filters, [], []

    def get(self, url, params=None, headers=None, timeout=None):
        self.urls.append(url)

        def answer(text, status=200): return SimpleNamespace(status_code=status, text=text, url=url)
        if url.endswith("/robots.txt"):
            return answer(ROBOTS)
        if "ecb" in url:
            return answer(ECB)
        if url.endswith("/olympic-games/"):
            return answer("".join(f'<a href="{JOB["category"]}{g}/">x</a><a href="{JOB["category"]}{g}/search">y</a>' for g in reversed(self.games)))
        if not params:
            return answer(PAGE)
        name = url.rstrip("/").rsplit("/", 1)[1]
        assert params["order"] == "price_asc" and params["size"] == 480 and (("started_days" in params) == (params.get("duration_selection") == "started_hours"))
        self.read.append((name, params.get("started_days", 0)) if name != "search" else (name, params["seller_ids[]"]))
        blocks = self.offers.get(name, [])
        box = (BOX if "seller_ids[]" in params else "") + f'<input type="text" name="started_days" value="{params.get("started_days", "")}" />'
        return answer((html_page(blocks) if blocks else EMPTY) + (box if self.filters else ""), self.bad.get(name, 200))


def item(i, games, title, price="&euro;1.00"):
    return block(i, title, price).replace("/w-w-f/unused-stamps/", f"/olympic-games/{games}/")


@pytest.fixture(autouse=True)
def olympic_list(tmp_path):
    path = tmp_path / "fixed_lists" / "olympic_delcampe.csv"
    path.write_text(HEAD + "".join(ROWS), encoding="utf-8")
    return path


def run(site, years="", now=NOW, ok=True, **env):
    mails = []
    code = scan.main(now=now, env={"FORCE_RUN": "1", "JOB": "olympic_delcampe", "YEARS": years, **env}, session=site,
                     sender=lambda s, h, c: mails.append((s, h)) or ok)
    return code, mails


@pytest.mark.parametrize("text, years", [
    ("1946-1960", (1946, 1960)), (" 1946 – 1960 ", (1946, 1960)), ("1952", (1952, 1952)), ("", (0, 9999)), ("1960-1946", None), ("46-60", None), ("abc", None), ("1946-", None)])
def test_years(text, years):
    assert olympic.read_years(text) == years


def test_wrong_years_stop_the_run():
    site = Site()
    assert run(site, "46-60") == (2, []) and site.read == []


# -- years ---------------------------------------------------------------------------------------
def test_an_interval_reads_the_games_near_the_years_and_only_its_sets():
    site = Site({"summer-1948-london": [item(1, "summer-1948-london", MONACO)], "summer-1952-helsinki": [item(2, "summer-1952-helsinki", "Austria 1952 Mi 969 MNH")]})
    code, [(subject, html)] = run(site, "1946-1950")
    assert site.read == [("summer-1948-london", 0), ("winter-1948-st-moritz", 0), ("summer-1952-helsinki", 0)]      # 1948: Games 1947 to 1952
    assert code == 0 and subject == "[STAMPS] Olympic sets on Delcampe (1946-1950): 1 new match(es)"
    assert "-1.html" in html and "-2.html" not in html and "Sets of 1946-1950." in html and "delcampe.net, run" in html
    site = Site()
    run(site, "1985")                                                                                              # no set of the list
    assert site.read == []


def test_the_games_of_the_year_before_are_read_for_medal_winners():
    site = Site(games=["summer-1983-x", "summer-1982-x", "summer-1988-x", "summer-1989-x"])
    run(site, "1984")
    assert [g for g, _ in site.read] == ["summer-1983-x", "summer-1988-x"]


# -- everything ----------------------------------------------------------------------------------
def test_everything_reads_only_what_the_year_searches_have_not_read():
    run(Site(), "1946-1960")
    site = Site()
    code, _ = run(site, "", NOW + timedelta(days=9, hours=1))
    days = dict(site.read)
    assert code == 0 and list(days) == GAMES                                             # oldest first, unclassified last
    assert [days[g] for g in GAMES[:4]] == [11, 11, 11, 11]                              # 9 days and an hour: 10, one more to be safe
    assert [days[g] for g in GAMES[4:]] == [0, 0, 0]                                     # 1984 and unclassified: never read
    again = Site()
    run(again, "", NOW + timedelta(days=10))
    assert {d for _, d in again.read} == {2}                                             # now everything was read yesterday


def test_a_games_is_only_covered_when_all_sets_near_it_were_searched():
    run(Site(), "1948")                                                                  # Helsinki 1952 was read, but not for the Austrian set of 1952
    site = Site()
    run(site, "", NOW + timedelta(days=1))
    assert dict(site.read)["summer-1948-london"] == 2 and dict(site.read)["summer-1952-helsinki"] == 0


def test_the_oldest_of_several_year_searches_counts():
    run(Site(), "1948")
    run(Site(), "1949-1955", NOW + timedelta(days=5))
    site = Site()
    run(site, "", NOW + timedelta(days=6))
    assert dict(site.read)["summer-1952-helsinki"] == 7                                  # for Monaco 1948 read 6 days ago


def test_a_new_set_or_max_price_is_searched_in_all_offers_a_removed_one_changes_nothing(olympic_list):
    run(Site())
    olympic_list.write_text(HEAD + "".join(ROWS[:-1]), encoding="utf-8")                 # got it
    site = Site()
    run(site, "", NOW + timedelta(days=1))
    assert {d for _, d in site.read} == {2}
    olympic_list.write_text(HEAD + "".join(ROWS[:-1]).replace("10.00;;;", "10.00;;5.00;"), encoding="utf-8")      # Austria 1952
    site = Site()
    run(site, "", NOW + timedelta(days=2))
    assert [g for g, d in site.read if d == 0] == ["summer-1952-helsinki", "other-unclassified"]


def test_a_set_that_came_into_the_list_after_a_games_was_read(olympic_list):
    run(Site())
    olympic_list.write_text(HEAD + "".join(ROWS) + "yes;Finland;1952;399-400;;Olympic Games Helsinki;set;2;;5.00;;;\n", encoding="utf-8")
    run(Site(), "1984", NOW + timedelta(days=1))                                         # the new row is known now, but Helsinki was not read for it
    site = Site()
    run(site, "", NOW + timedelta(days=2))
    assert dict(site.read)["summer-1952-helsinki"] == 0 and dict(site.read)["summer-1948-london"] == 3


def test_the_newest_search_of_a_year_counts():
    run(Site(), "1946-1950")
    run(Site(), "1948-1955", NOW + timedelta(days=5))
    site = Site()
    run(site, "", NOW + timedelta(days=6))
    assert dict(site.read)["summer-1948-london"] == 2


def test_the_games_are_used_in_a_whole_run():
    g = "winter-1984-sarajevo"
    [(_, html)] = run(Site({g: [item(1, g, "Yugoslavia 1984 Olympic Games 4v MNH")]}), "1984")[1]
    assert "Yugoslavia 1984 · 2025-2028" in html


def test_an_interval_is_always_read_completely():
    run(Site(), "1948")
    site = Site()
    run(site, "1948", NOW + timedelta(days=1))
    assert {d for _, d in site.read} == {0}


def test_new_offers_only_and_send_again():
    offers = {"summer-1948-london": [item(1, "summer-1948-london", MONACO)]}
    assert len(run(Site(offers), "1948")[1]) == 1 and run(Site(offers), "1948")[1] == []
    site = Site(offers)
    [(_, html)] = run(site, "", NOW + timedelta(days=1), SEND_AGAIN="1")[1]
    assert "-1.html" in html and {d for _, d in site.read} == {0}


def test_a_failed_email_remembers_nothing():
    offers = {"summer-1948-london": [item(1, "summer-1948-london", MONACO)]}
    assert run(Site(offers), "1948", ok=False)[0] == 1 and not olympic.READ_F.exists()
    assert len(run(Site(offers), "1948")[1]) == 1 and olympic.READ_F.exists()


def test_a_stopped_run_goes_on_from_there():
    offers = {"summer-1948-london": [item(1, "summer-1948-london", MONACO)]}
    code, [(_, html)] = run(Site(offers, {"summer-1952-helsinki": 403}))
    assert code == 1 and "-1.html" in html
    record = state.load_runs(state.RUNS_F)["jobs"]["olympic_delcampe"]["runs"][0]
    assert "HTTP 403" in record["error"] and "summer-1952-helsinki" in record["error"]
    site = Site()
    run(site, "", NOW + timedelta(days=1))
    assert [d for _, d in site.read] == [2, 2, 0, 0, 0, 0, 0]


def test_too_long_for_one_run(monkeypatch):
    clock = iter(range(0, 10 ** 6, 2500))                                                # each look at the clock: 2500 seconds later
    monkeypatch.setattr(olympic.time, "monotonic", lambda: next(clock))
    offers = {"summer-1948-london": [item(1, "summer-1948-london", MONACO)]}
    site = Site(offers)
    code, [(_, html)] = run(site)
    assert code == 0 and [g for g, _ in site.read] == GAMES[:2] and "NOT FINISHED: 5 Olympic Games left" in html


def test_a_filter_that_is_ignored_is_an_error():
    run(Site())
    site = Site(filters=False)
    code, _ = run(site, "", NOW + timedelta(days=1))
    assert code == 1 and len(site.read) == 1
    assert "not only from this time" in state.load_runs(state.RUNS_F)["jobs"]["olympic_delcampe"]["runs"][0]["error"]


def test_problems_at_the_start_are_errors(monkeypatch):
    assert run(Site(games=[]))[0] == 1 and "no Olympic Games" in state.load_runs(state.RUNS_F)["jobs"]["olympic_delcampe"]["runs"][0]["error"]
    monkeypatch.setattr(delcampe, "allowed", lambda s: lambda path: False)
    site = Site()
    assert run(site)[0] == 1 and site.read == [] and len(site.urls) == 1                 # only the exchange rates


def test_slowly_and_up_to_the_highest_max_price(monkeypatch):
    pauses = []
    monkeypatch.setattr(delcampe.time, "sleep", pauses.append)
    asked = []
    read = olympic.read_category
    monkeypatch.setattr(olympic, "read_category", lambda job, limit, *a, **k: asked.append(round(limit / 1.015, 2)) or read(job, limit, *a, **k))
    run(Site(), "1948-1952")
    assert pauses == [5] * 4 and asked == [7.5, 7.5, 7.5]                                # overview + 3 Games; Monaco: 25 % of 30 €
    asked.clear()
    site = Site()
    run(site, "1948-1984")
    assert asked == [7.5, 7.5, 7.5, 20.0, 5.0, 5.0] and sum("robots" in u for u in site.urls) == 1      # each Games its own limit
    asked.clear()
    run(Site(), "1984")
    assert asked == [5.0, 5.0]                                                           # at least the limit of sets without a price


def test_the_unclassified_offers_are_read_up_to_the_highest_limit_of_all_sets(monkeypatch):
    asked = {}
    def read(job, limit, *a, **k):
        asked[job["category"].rstrip("/").rsplit("/", 1)[1]] = round(limit / 1.015, 2)
        return {"offers": {"1": {"id": "1", "title": MONACO, "url": "u", "shown": "x", "eur": 1.0, "auction": False}}, "read": 1, "error": None,
                "up_to": 9.99 if "unclassified" in job["category"] else None}
    monkeypatch.setattr(olympic, "read_category", read)
    [(_, html)] = run(Site())[1]
    assert asked["other-unclassified"] == 20.0 and asked["summer-1984-los-angeles"] == 5.0
    assert "NOT COMPLETE: other-unclassified only up to 9.99 € could be read." in html


def test_what_was_sent_is_remembered_longer():
    offers = {"summer-1948-london": [item(1, "summer-1948-london", MONACO)]}
    run(Site(offers), "1948")
    run(Site(), "1948", NOW + timedelta(days=300))
    assert state.load_sent(state.SENT_F)["olympic_delcampe"] == {"1": "2026-12-25"}
    run(Site(offers), "1948", NOW + timedelta(days=301))                                 # still for sale: not new again
    assert state.load_sent(state.SENT_F)["olympic_delcampe"] == {"1": "2027-10-22"}


# -- which set -----------------------------------------------------------------------------------
@pytest.mark.parametrize("games, title, michel", [
    ("winter-1984-sarajevo", "Yugoslavia 1984 Olympic Games 4v MNH", "2025-2028"), ("summer-1984-los-angeles", "Yugoslavia 1984 Olympic Games 4v MNH", "2048-2051"),
    ("other-unclassified", "Yugoslavia 1984 Olympic Games 4v MNH", None), ("summer-1980-moscow", "Yugoslavia 1984 Olympic Games 4v MNH", None),
    ("summer-1980-moscow", "Yugoslavia 1984 Mi 2025-2028 MNH", "2025-2028"),             # the number is sure
    ("summer-1984-los-angeles", "Greece 1984 JO 5v MNH", "1554-1558"),                  # the list does not name the Games
    ("summer-1960-rome", "Hungary 1960 Olympic Games 11v MNH", "1686A-1696A"), ("summer-1960-rome", "Hungary 1960 Olympic Games 11v imperforate MNH", "1686B-1696B"),
    ("summer-1960-rome", "Poland 1960 Olympic Games 8v MNH", None), ("summer-1960-rome", "Poland 1960 Olympic Games 8v imperf MNH", "1166B-1173B"),
    ("other-unclassified", "Austria 1952 Olympic Games MNH", "969"),
    ("summer-1960-rome", "Mexico Hungary 1960 set MNH", "1686A-1696A"),
    ("summer-1948-london", "Monaco 1948 Olympic Games carte maximum", None), ("summer-1948-london", "Monaco 1948 Olympische Spelen briefomslag", None),
])
def test_the_games_tell_sets_of_one_year_apart(olympic_list, games, title, michel):
    sets = olympic.sets_of(dict(JOB, list=str(olympic_list)), (0, 9999))
    by_country = {c: [s for s in sets if s.country == c] for c in {s.country for s in sets}}
    offer = {"url": f"https://www.delcampe.net/en_GB/collectables/stamps/olympic-games/{games}/x-1.html"}
    s, _ = find(title, by_country, Words(JOB, CFG), 2026, lambda pool: olympic.narrow_games(offer, pool))
    assert (s and s.michel) == michel


def test_winter_and_summer_when_the_list_names_no_city():
    a, b = (SimpleNamespace(title=t) for t in ("Winter Olympics", "Olympic Games"))
    def pick(games): return olympic.narrow_games({"url": f"/olympic-games/{games}/x"}, [a, b])
    assert pick("summer-1984-los-angeles") == [b] and pick("winter-1984-sarajevo") == [a, b]


def test_single_stamps_do_not_take_the_places_of_complete_sets():
    g = "summer-1948-london"
    offers = [item(i, g, f"Monaco 1948 Olympic Games stamp {'abcd'[i]}", f"&euro;0.{i + 1}0") for i in range(4)] \
        + [item(10 + i, g, f"{MONACO} {'abcd'[i]}", f"&euro;{i + 1}.00") for i in range(4)]
    [(_, html)] = run(Site({g: offers}), "1948")[1]
    assert [i for i in (0, 1, 2, 3, 10, 11, 12, 13) if f"-{i}.html" in html] == [0, 10, 11, 12]
    assert "country + year, Olympics in the title" in html and "WWF" not in html


# -- one seller ----------------------------------------------------------------------------------
def test_one_seller_with_and_without_years():
    offers = {"search": [item(1, "summer-1948-london", MONACO, "&euro;50.00"), item(2, "summer-1952-helsinki", "Austria 1952 Mi 969 MNH"),
                         item(3, "summer-1948-london", "Monaco 1948 Olympic Games stamp a"), item(4, "summer-1948-london", "Monaco 1948 Olympic Games stamp b")]}
    site = Site(offers)
    code, [(subject, html)] = run(site, SELLER="hanmart")
    assert code == 0 and subject == "[STAMPS] Olympics sets from hanmart on Delcampe: 4 offer(s)" and html.count("OVER YOUR LIMIT") == 1
    assert site.read == [("search", "107594")] and not olympic.READ_F.exists() and not state.SENT_F.exists()
    [(subject, html)] = run(Site(offers), "1950-1955", SELLER="hanmart")[1]
    assert subject == "[STAMPS] Olympics sets from hanmart on Delcampe (1950-1955): 1 offer(s)" and "-2.html" in html


# -- project -------------------------------------------------------------------------------------
def test_only_when_named_and_without_ebay(monkeypatch):
    ran = []
    monkeypatch.setattr(scan, "get_token", lambda *a: ran.append("token") or "T")
    monkeypatch.setattr(scan, "run_job", lambda job, *a, **k: ran.append(job["name"]) or {"status": "ok", "health": []})
    scan.main(now=NOW, env={"FORCE_RUN": "1", "JOB": "olympic_delcampe"}, sender=lambda *a: True)
    assert ran == ["olympic_delcampe"]
    scan.main(now=NOW, env={"FORCE_RUN": "1"}, sender=lambda *a: True)
    assert ran.count("olympic_delcampe") == 1 and "olympic" in ran


def test_config_and_workflow():
    ebay = next(j for j in CFG["jobs"] if j["name"] == "olympic")
    assert all(JOB[k] == ebay[k] for k in ("list", "nominal_share", "shop_shares", "unpriced_max_eur"))
    assert JOB["pause_seconds"] == 5 and JOB["max_minutes"] == 100 and "Carte maximum" in JOB["exclude_words"] and "Briefomslag*" in JOB["exclude_words"]
    wf = (ROOT / ".github" / "workflows" / "scan_olympic_delcampe.yml").read_text(encoding="utf-8")
    assert "JOB:                olympic_delcampe\n" in wf and "schedule:" not in wf and "cron:" not in wf and "EBAY" not in wf and "(on request)" in wf
    assert "YEARS:              ${{ inputs.years }}\n" in wf and "SELLER:             ${{ inputs.seller }}\n" in wf
    assert "SEND_AGAIN:         ${{ inputs.send_again && '1' || '0' }}" in wf and "timeout-minutes: 140" in wf and "inputs." not in wf.split("run: python")[1]
    assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf and "if: always()" in wf and "ref: ${{ github.ref_name }}" in wf
    assert "git add data/sent_items.json docs/data/" in wf and "data/olympic" not in wf
    assert all(f"secrets.{s}" in wf for s in ("EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"))
