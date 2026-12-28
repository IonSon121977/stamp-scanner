"""Job "romania_delcampe": the Romania want list on Delcampe. Titles are real ones or in their style (28 Dec 2026)."""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import scan
from conftest import ROOT
from sslib import delcampe, delcampe_romania as romania, state
from sslib.offers import OVER
from sslib.wantlist import Entry, load_csv, parse_michel, write_csv
from test_delcampe import ECB, ROBOTS, block, html_page
from test_delcampe_seller import BOX, EMPTY, PAGE

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
JOB = next(j for j in CFG["jobs"] if j["name"] == "romania_delcampe")
STAMPS = "/en_GB/collectables/stamps/"
UNUSED, BLOCKS = "romania-1948-republics/unused-stamps-2", "romania/blocks-sheetlets"
NOW = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
ENV = {"JOB": "romania_delcampe", "FORCE_RUN": "1", "EMAIL_FROM": "a@x", "EMAIL_PASSWORD": "p", "EMAIL_TO": "b@x"}


def row(michel, year, top=5.0, kind="", nominal=None, check=""):
    p = parse_michel(michel)
    return Entry("Romania", michel, p["start"], p["end"], kind or p["kind"], p["variant"], p["extra"], "Set", None if nominal else 20.0, top, "list", nominal, check, year)


ROWS = [row("437-442", 1932, 25), row("867-873", 1945, 6), row("867-873", 1945, 20, kind="Kleinbogen"), row("1658-1661 Zf", 1957), row("1738A-1749A", 1958), row("1738B-1749B", 1958, 8),
        row("2838-2839", 1970, 1.9), row("BL100", 1972, 3), row("Bl 117", 1974, 2), row("Block 624", 2015, 2.82, nominal=16.6), row("Block 624 I+II", 2015, 5.64, nominal=33.2),
        row("8018-8021", 2022, 5.27, nominal=31.0), row("8041-8044", 2022, 5.1, nominal=30.0, check="not confirmed")]
WORDS, INDEX = romania.Words(JOB, CFG), romania.by_number(ROWS)


def find(title, category=UNUSED):
    hits, why = romania.find(title, f"https://www.delcampe.net{STAMPS}{category}/x-1.html", INDEX, WORDS, 2026)
    return [(e.michel, how) for e, how in hits] or why


# -- which offers fit -----------------------------------------------------------------------------
@pytest.mark.parametrize("title, michel", [
    ("ROMANIA 1932 National Scout Jamboree Sibiu Michel 437-442 Mint (€ 110)", "437-442"), ("Romania 1932 Mi#437-442 mint hinged", "437-442"), ("1932 - Jamboree MH Michel No 437/442", "437-442"),
    ("Romania Yv. 430/35, Mi 437/42**, MNH", "437-442"), ("Rumänien Mich. Nr. 437-42 *", "437-442"), ("Romania Mi 437-442 mint never hinged", "437-442"),
    ("Romania 1958 Mi 1738A-1749A MNH", "1738A-1749A"), ("Romania 1958 Mi 1738B-1749B MNH", "1738B-1749B"), ("Rumänien 2022 Mi 8018-21 A **", "8018-8021"),
    ("Romania 1957 Mi 1658-1661 Zf MNH", "1658-1661 Zf"),
    ("1974 - Skylab Mi No Block 117 MNH", "Bl 117"), ("Romania 1974 Mi# Block 117 ** MNH", "Bl 117"), ("Romania MICHEL NO bl.117 MNH", "Bl 117"), ("Romania, MNH, 1974, Mi. Bl. nr. 117 Skylab", "Bl 117"),
    ("ROUMANIE 1972 yvert BF 101, Michel Block 100 NEUF** MNH", "BL100"), ("Romania Mi 3066 Bl 100 MNH", "BL100"), ("Romania Block 100 Michel MNH", "BL100")])
def test_michel_number(title, michel):
    assert find(title) == [(michel, romania.MICHEL)]


@pytest.mark.parametrize("title, michel", [("Rumänien 2838-2839 (kompl.Ausg.) postfrisch 1970 EXPO70, Osaka", "2838-2839"), ("Rumänien Block 117 ** 6€ Skylab 1974", "Bl 117"),
                                           ("Romania Block624II (complete issue) unmounted mint / never hinged 2015 Toys", "Block 624"), ("Rumänien 8018A-8021A (kompl.Ausg.) postfrisch 2022", "8018-8021")])
def test_number_without_the_word_michel_needs_the_year(title, michel):
    assert find(title) == [(michel, romania.UNNAMED)]


@pytest.mark.parametrize("title, why", [
    ("Rumänien 2838-2839 postfrisch Osaka", "not a number of the list"), ("Rumänien 2838-2839 postfrisch 1975", "not a number of the list"), ("Romania Block 117 MNH", "another year or catalogue"),
    ("Roumanie 1972 BL 100 ** Sauvez Venise", "another year or catalogue"), ("ROUMANIE - BLOC N°117 ** (1974)", "another year or catalogue"), ("ROUMANIE 1970 N° 2838-2839 **", "not a number of the list"),
    ("Roumanie YT Bloc 117 neuf ** 1974", "another year or catalogue"), ("Roemenie Y/T blok 117 (**) 1974", "another year or catalogue"), ("Romania 1974 Mi 3200 Yvert Bloc 117 MNH", "another year or catalogue"),
    ("Romania 1970 Scott 2838-2839 MNH", "not a number of the list"), ("Romania 1975 Mi 437-442 MNH", "another year or catalogue"), ("Romania 1934 Mi Block 117 MNH", "another year or catalogue"),
    ("Romania Mi 437-441 MNH", "not a number of the list"), ("Romania 1958 Mi 1738-1749 MNH", "not a number of the list"), ("Romania 1957 Mi 1658-1661 MNH", "not a number of the list"),
    ("Romania 1932 Mi 437-442 Zf MNH", "not a number of the list"), ("Romania 1932 Mi 437-442 sheetlet MNH", "not a number of the list"), ("Rumänien 2838-2839 Kleinbogen ** 1970", "not a number of the list"), ("Souvenir Block 100 Lei MNH 1972", "not a number of the list"), ("Airmail Block 117.30 MNH 1974", "not a number of the list"),
    ("Romania 1932 Mi 437-442 used", "used / cover"), ("Roumanie 1932 Mi 437-442 oblitéré", "used / cover"), ("Romania Mi 437-442 FDC", "used / cover"),
    ("Romania 1932 Mi 437-442 (*)", "without gum"), ("Romania 1932 Mi 437-442 ( * )", "without gum"), ("Rumänien Mi 437-442 ungebraucht ohne Gummi", "without gum"),
    ("Romania collection Mi 437-442 MNH", "lot"), ("Romania Mi 437-442 maximum card", "not stamps only")])
def test_what_does_not_fit(title, why):
    assert find(title) == why


def test_sheets_only_for_the_sheet():
    assert find("Rumänien 1945 Mi 867-873 Kleinbogen **") == find("Romania 1945 Mi 867-873 sheetlet MNH") == [("867-873", romania.MICHEL)]
    assert romania.find("Rumänien 1945 Mi 867-873 Kleinbogen **", "/unused-stamps/", INDEX, WORDS, 2026)[0][0][0].kind == "Kleinbogen"
    assert romania.find("Rumänien 1945 Mi 867-873 **", "/unused-stamps/", INDEX, WORDS, 2026)[0][0][0].kind == ""


def test_both_types_of_a_block_are_one_offer():
    assert find("Old Toys 2015 EUROPA Romania Mi Bl.624 I+II MNH") == [("Block 624 I+II", romania.MICHEL)]
    assert find("Old Toys 2015 Romania Mi Bl.624 I MNH") == find("Romania 2015 Mi Block 624 II MNH") == [("Block 624", romania.MICHEL)]
    assert find("Romania 1932 Mi 437-442 I MNH") == "not a number of the list"


def test_other_categories_need_a_mint_word():
    for title in ("Romania 1974 Mi Block 117 MNH", "Romania 1974 Mi Block 117 **", "Roumanie 1974 Mi Block 117 neuf", "Romania 1974 Mi Block 117 never hinged", "Romania 1974 Mi Block 117 sans charnière"):
        assert find(title, BLOCKS) == [("Bl 117", romania.MICHEL)], title
    assert find("Romania 1974 Mi Block 117", BLOCKS) == "not said that it is unused" and find("Romania 1974 Mi Block 117") == [("Bl 117", romania.MICHEL)]


def test_hinged_words_are_words_of_the_other_jobs():
    base = next(j for j in CFG["jobs"] if j["name"] == JOB["words_from"])
    assert set(JOB["hinged_words"]) <= set(base["used_words"])


# -- the cheapest of each set -----------------------------------------------------------------------
def offer(i, title, eur, auction=False, category=UNUSED):
    return {"id": str(i), "title": title, "url": f"https://www.delcampe.net{STAMPS}{category}/x-{i}.html", "shown": f"€{eur}", "eur": eur, "auction": auction}


def lines(offers, any_price=False, sent=()):
    best, why = romania.cheapest(offers, ROWS, JOB, CFG, 2026, any_price)
    return [(m["item_id"], m["theme"], *m["hits"]) for m in romania.rows_of(best, dict.fromkeys(sent, "x"))], why


def test_three_cheapest_and_one_unsure():
    many = [offer(i, f"Romania 1970 Mi 2838-2839 MNH a{i}", 1 + i / 10) for i in range(5)] + [offer(9, "Rumänien 2838-2839 postfrisch 1970", 0.5), offer(8, "Rumänien 2838-2839 ** 1970", 0.6)]
    assert [x[0] for x in lines(many)[0]] == ["9", "0", "1", "2"]
    assert "no. 1 of 7 by price" in lines(many)[0][0][2] and "check the picture" in lines(many)[0][0][2] and "no. 3 of 7" in lines(many)[0][1][2]


def test_lines_of_the_email():
    got = lines([offer(1, "Romania 1932 Mi 437-442 MNH", 5), offer(2, "Romania 1932 Mi 437-442 *", 6), offer(3, "Romania Mi 437-442 MH", 7), offer(4, "Romania 2022 Mi 8041-44 mint never hinged", 5)])[0]
    assert got[0][1] == "437-442 · Set · Michel 20.00 € · max 25.00 €" and got[3][1] == "8041-8044 · Set · nominal 30.00 RON · max 5.10 € · CHECK: not confirmed"
    assert ["with hinge" in x[2] for x in got] == [False, True, True, False] and all(len(x) == 3 for x in got)


def test_max_price_and_the_same_offer_twice():
    got, why = lines([offer(1, "Romania 1932 Mi 437-442 MNH", 25.3), offer(2, "Romania 1932 Mi 437-442 **", 25.5), offer(3, "Romania 1932 Mi 437-442 MNH", 25.3), offer(4, "Romania Mi 437-442 postfrisch", None)])
    assert [x[0] for x in got] == ["1"] and why == {"match": 1, "too expensive": 1, "the same offer again": 1, "price not readable": 1}
    assert [x[-1] == OVER for x in lines([offer(1, "Romania 1932 Mi 437-442 MNH", 25.3), offer(2, "Romania 1932 Mi 437-442 **", 90.0)], any_price=True)[0]] == [False, True]
    assert lines([offer(1, "Romania 1932 Mi 437-442 MNH", 5)], sent=["1"])[0] == []


def test_how_far_a_category_is_read():
    assert romania.limit_of({"years": [1971, 1980]}, ROWS) == 3 and romania.limit_of({"years": [1931, 1931]}, ROWS) == 25 and romania.limit_of({"years": [1990, 1999]}, ROWS) == 0
    assert romania.limit_of({}, ROWS) == 25 and romania.limit_of({"blocks": True}, ROWS) == 5.64 and romania.limit_of({"years": [1990, 1999]}, [row("437-442", None, 9)]) == 9


# -- whole runs ------------------------------------------------------------------------------------
class Site:
    """{category: [blocks]}; a category in `closed` answers 403."""
    def __init__(self, offers=None, closed=()):
        self.offers, self.closed, self.read = offers or {}, closed, []

    def get(self, url, params=None, headers=None, timeout=None):
        def answer(text, status=200): return SimpleNamespace(status_code=status, text=text, url=url)
        if url.endswith("/robots.txt"):
            return answer(ROBOTS)
        if "ecb" in url:
            return answer(ECB)
        if not params:
            return answer(PAGE)
        name = url.split("/stamps/")[1].strip("/")
        self.read.append((name, params.get("seller_ids[]") or params.get("started_days", 0)))
        blocks = self.offers.get(name, [])
        return answer((html_page(blocks) if blocks else EMPTY) + (BOX if "seller_ids[]" in params else "") + f'<input name="started_days" value="{params.get("started_days", "")}" />', 403 if name in self.closed else 200)


def item(i, category, title, price="&euro;1.00"):
    return block(i, title, price).replace("/w-w-f/unused-stamps/", f"/{category}/")


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(delcampe.time, "sleep", lambda s: None)
    before = scan.load_config

    def start(site, rows=ROWS, now=NOW, ok=True, **env):
        write_csv(rows, tmp_path / "own.csv")

        def config(**k):
            cfg = before(**k)
            next(j for j in cfg["jobs"] if j["name"] == "romania_delcampe")["wantlist"] = str(tmp_path / "own.csv")
            return cfg
        monkeypatch.setattr(scan, "load_config", config)
        mails = []
        code = scan.main(now=now, env=dict(ENV, **env), session=site, sender=lambda s, h, c: mails.append((s, h)) or ok)
        return code, mails
    return start


SKYLAB = "Romania 1974 Mi Block 117 MNH"
ALL = [c["path"] for c in JOB["categories"]]


def test_first_run_reads_everything_later_ones_only_what_is_new(run):
    site = Site({UNUSED: [item(1, UNUSED, SKYLAB)]})
    code, [(subject, html)] = run(site)
    assert code == 0 and subject == "[STAMPS] Romania on Delcampe: 1 new match(es)" and "delcampe.net" in html and "Bl 117 · Set · Michel 20.00 € · max 2.00 €" in html
    assert UNUSED in dict(site.read) and set(dict(site.read).values()) == {0} and "Only the offers added" not in html
    assert "romania-1948-republics/unused-stamps-3" not in dict(site.read)                       # no set of 1981-1990 in this list
    site = Site({UNUSED: [item(1, UNUSED, SKYLAB), item(2, UNUSED, "Romania 1974 Mi Bl. 117 **")]})
    code, [(_, html)] = run(site, now=NOW + timedelta(days=3))
    assert set(dict(site.read).values()) == {4} and "Only the offers added since the last run" in html and "-2.html" in html and "-1.html" not in html
    assert state.load_runs(state.RUNS_F)["jobs"]["romania_delcampe"]["runs"][0]["entries"] == len(ROWS)


def test_a_changed_list_or_send_again_reads_everything(run):
    run(Site())
    changed = Site()
    run(changed, rows=ROWS[:-1] + [row("8041-8044", 2022, 4.0, nominal=30.0)])
    assert set(dict(changed.read).values()) == {0}
    site = Site({UNUSED: [item(1, UNUSED, SKYLAB)]})
    run(site, rows=ROWS[:-1])
    again = Site({UNUSED: [item(1, UNUSED, SKYLAB)]})
    assert run(again, rows=ROWS[:-1])[1] == [] and set(dict(again.read).values()) == {1}
    again = Site({UNUSED: [item(1, UNUSED, SKYLAB)]})
    assert "Everything again" in run(again, rows=ROWS[:-1], SEND_AGAIN="1")[1][0][1] and set(dict(again.read).values()) == {0}


def test_an_offer_that_is_still_online_stays_remembered(run):
    run(Site({UNUSED: [item(1, UNUSED, SKYLAB)]}))
    assert run(Site({UNUSED: [item(1, UNUSED, SKYLAB)]}), now=NOW + timedelta(days=9))[1] == []
    assert list(state.load_sent(state.SENT_F)["romania_delcampe"].values()) == ["2027-01-06"]


def test_a_blocked_category_stops_the_run_and_is_read_completely_next_time(run):
    order = [c for c in ALL if "stamps-3" not in c]
    site = Site(closed=[order[2]])
    assert run(site)[0] == 1 and [c for c, _ in site.read] == order[:3]
    site = Site()
    assert run(site)[0] == 0 and [d for _, d in site.read] == [1, 1] + [0] * (len(order) - 2)


def test_nothing_is_remembered_when_the_email_failed(run):
    assert run(Site({UNUSED: [item(1, UNUSED, SKYLAB)]}), ok=False)[0] == 1
    site = Site({UNUSED: [item(1, UNUSED, SKYLAB)]})
    assert len(run(site)[1]) == 1 and set(dict(site.read).values()) == {0}


def test_more_offers_than_delcampe_shows(run, monkeypatch):
    real = romania.read_category
    monkeypatch.setattr(romania, "read_category", lambda job, *a, **k: dict(real(job, *a, **k), up_to=1.5 if UNUSED in job["category"] else None))
    assert f"NOT COMPLETE: {UNUSED} only up to 1.50 €" in run(Site({UNUSED: [item(1, UNUSED, SKYLAB)]}))[1][0][1]


def test_only_one_seller(run):
    shop = "romania/search"
    site = Site({shop: [item(1, UNUSED, SKYLAB, "&euro;9.00"), item(2, BLOCKS, "Romania 1972 Mi Block 100 MNH"), item(3, UNUSED, "Romania 1970 Mi 2838-2839 MNH"), item(4, UNUSED, "Rumänien 2838-2839 ** 1970")]})
    code, [(subject, html)] = run(site, SELLER="https://www.delcampe.net/en_GB/collectables/user/profile/107594-hanmart")
    assert code == 0 and site.read == [(shop, "107594")] and "4 offer(s)" in subject and "Romania sets from" in subject
    assert html.count(OVER) == 1 and "3 different sets of your list" in html and not romania.READ_F.exists() and not state.SENT_F.exists()


def test_config_of_the_job():
    other = next(j for j in CFG["jobs"] if j["name"] == "romania")
    assert JOB["wantlist"] == other["wantlist"] and JOB["pause_seconds"] == 5 and (JOB["per_set"], JOB["per_unsure"]) == (3, 1)
    assert not [c for c in ALL if "search" in c or "/used-stamps" in c]
    assert all(any(romania.limit_of(c, [e]) for c in JOB["categories"] if c.get("years")) for e in load_csv(ROOT / JOB["wantlist"]))        # every period has a category


def test_workflow_runs_on_request_without_ebay_keys():
    wf = (ROOT / ".github" / "workflows" / "scan_romania_delcampe.yml").read_text(encoding="utf-8")
    active = [x.strip() for x in wf.splitlines() if not x.lstrip().startswith("#")]
    assert "JOB:                romania_delcampe\n" in wf and "schedule:" not in active and "(on request)" in active[0] and "EBAY" not in wf and "years" not in wf
    assert "SELLER:             ${{ inputs.seller }}" in active and "SEND_AGAIN:         ${{ inputs.send_again && '1' || '0' }}" in active
    assert "group: stamp-scan-state" in wf and "git add data/sent_items.json docs/data/" in wf and "ref: ${{ github.ref_name }}" in wf and "data/wantlist" not in wf
