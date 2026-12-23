"""The daily run end to end, with a fake eBay session and a fake mail sender."""

import json
from datetime import datetime, timezone

import pytest

import scan
from sslib import health, state

ENV = {"EBAY_CLIENT_ID": "ID", "EBAY_CLIENT_SECRET": "S", "FORCE_RUN": "1",
       "EMAIL_FROM": "a@x", "EMAIL_PASSWORD": "p", "EMAIL_TO": "b@x"}
NOW = datetime(2026, 12, 18, 8, 5, tzinfo=timezone.utc)          # 09:05 Vienna (winter)


def listing(i, title, value, created="2026-12-18T07:00:00.000Z", auction=False, bid=None):
    it = {"itemId": f"v1|{i}|0", "title": title, "price": {"value": str(value), "currency": "EUR"},
          "buyingOptions": ["AUCTION"] if auction else ["FIXED_PRICE"], "itemCreationDate": created,
          "itemEndDate": "2026-12-25T18:00:00.000Z", "itemWebUrl": f"https://www.ebay.at/itm/{i}"}
    if bid is not None:
        it["currentBidPrice"] = {"value": str(bid), "currency": "EUR"}
    return it


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


class FakeEbay:
    """items: listings for the Romania category (47169), or {category: listings}. Other categories
    answer "3 listings exist, none new" so they raise no health warning."""
    def __init__(self, items, token_status=200, search_status=200):
        self.by_cat = items if isinstance(items, dict) else {"47169": items}
        self.token_status, self.search_status, self.searches = token_status, search_status, []

    def post(self, url, **k):
        return Resp(self.token_status, {"access_token": "T"})

    def get(self, url, **k):
        p = k["params"]
        self.searches.append((p["category_ids"], p.get("q", "")))
        if p["category_ids"] not in self.by_cat:
            return Resp(self.search_status, {"total": 3, "itemSummaries": []})
        items = self.by_cat[p["category_ids"]]
        return Resp(self.search_status, {"total": len(items), "itemSummaries": items})


class Mail:
    def __init__(self, ok=True):
        self.sent, self.ok = [], ok

    def __call__(self, subject, html, cfg):
        self.sent.append((subject, html))
        return self.ok


ITEMS = [
    listing(1, "Rumänien 1932 Mi.Nr. 303-307 postfrisch **", 5.5),
    listing(2, "Rumänien Mi.Nr. 303-307 postfrisch **", 9.0),                 # too expensive
    listing(3, "Rumänien Mi.Nr. 320-328 gestempelt", 2.0),                     # used
    listing(4, "Rumänien Mi 336-338 *", 30.0, auction=True, bid=4.0),          # auction: bid counts
    listing(5, "1934 Mi.Nr. 339-345 postfrisch", 3.0),                         # no country word
]


def run(items, env=ENV, now=NOW, mail=None, **kw):
    mail = mail if mail is not None else Mail()
    ebay = FakeEbay(items, **kw)
    code = scan.main(now=now, env=env, session=ebay, sender=mail)
    return code, mail, ebay, state.load_runs(state.RUNS_F)


def newer_year():
    return datetime.now(timezone.utc).year


def test_matches_are_emailed_once_and_logged():
    code, mail, ebay, runs = run(ITEMS)
    mint = "(postfrisch, MNH, mint, ungebraucht)"
    newer = [s for s in ebay.searches if s[0] == "4744"]             # Belgium after 2015: one per year
    assert newer == [("4744", f"{y} {mint}") for y in range(2016, newer_year() + 1)]
    olympic = [s for s in ebay.searches if s[0] == "260"]            # 7 Olympic + 11 football words + WWF
    assert len(olympic) == 19 and olympic[18] == ("260", f"WWF {mint}") and olympic[7] == ("260", f"Fußball {mint}") and olympic[0] == ("260", f"Olympia {mint}")
    assert code == 0 and ebay.searches[:-len(newer) - len(olympic)] == [("47169", "(postfrisch, MNH, mint, ungebraucht, Falz)"),
                                           ("139790", mint), ("162069", mint)]   # no wanted rows -> no search
    [(subject, html)] = mail.sent
    assert subject == "[STAMPS] Romania: 3 new match(es)"
    assert "itm/5" in html                                    # no country name needed: the category decides
    assert "https://www.ebay.at/itm/1" in html and "https://www.ebay.at/itm/4" in html
    assert "itm/2" not in html and "itm/3" not in html
    assert "Mi.Nr. 303-307" in html and "max 6.00" in html and "Auction" in html
    assert "303-307 · 50 Ani Societatea de Geografie · Michel 26.00 € · max 6.00 €" in html
    r = runs["jobs"]["romania"]["runs"][0]
    assert (r["status"], r["checked"], r["matches"], r["entries"], r["trigger"]) == ("ok", 5, 3, 94, "manual")
    assert set(state.load_sent(state.SENT_F)["romania"]) == {"v1|1|0", "v1|4|0", "v1|5|0"}

    code, mail, _, runs = run(ITEMS)                                  # same listings again
    assert mail.sent == [] and runs["jobs"]["romania"]["runs"][0]["matches"] == 0


def test_no_match_no_email_but_run_logged():
    code, mail, _, runs = run([ITEMS[1]])
    assert code == 0 and mail.sent == []
    assert runs["jobs"]["romania"]["runs"][0]["status"] == "ok"


def test_email_failure_is_retried_next_run():
    code, mail, _, runs = run(ITEMS, mail=Mail(ok=False))
    assert code == 1 and runs["jobs"]["romania"]["runs"][0]["status"] == "email failed"
    assert not any(state.load_sent(state.SENT_F).values())
    assert state.cutoff_for(runs, "romania", 60) is None              # no ok run yet -> look again
    code, mail, _, _ = run(ITEMS)
    assert len(mail.sent) == 1


def test_cutoff_comes_from_last_ok_run():
    run([])
    runs = state.load_runs(state.RUNS_F)
    assert state.cutoff_for(runs, "romania", 60) == datetime(2026, 12, 18, 7, 5, tzinfo=timezone.utc)


def test_ebay_error_is_logged_and_warned_after_two_runs():
    code, mail, _, runs = run(ITEMS, token_status=401)
    assert code == 1 and mail.sent == []
    r = runs["jobs"]["romania"]["runs"][0]
    assert r["status"] == "error" and "HTTP 401" in r["error"]
    code, mail, _, _ = run(ITEMS, token_status=401)
    assert [s for s, _ in mail.sent] == ["[STAMPS HEALTH] 6 problem(s)"]      # one e-mail, all jobs
    code, mail, _, _ = run(ITEMS, token_status=401)
    assert mail.sent == []                                            # once per problem
    assert json.loads(health.HEALTH_F.read_text())["scopes"]["romania"][0]["key"] == "romania:error"


def test_zero_results_everywhere_is_a_health_issue():
    run({"47169": [], "139790": [], "162069": []})
    run({"47169": [], "139790": [], "162069": []})
    data = json.loads(health.HEALTH_F.read_text())
    assert [i["key"] for i in data["scopes"]["romania"]] == ["romania:no-results"]
    assert [i["key"] for i in data["scopes"]["motifs"]] == ["motifs:no-results"]
    assert data["scopes"]["wanted"] == []                     # nothing wanted -> nothing searched, no warning


@pytest.mark.parametrize("utc_hour, month, runs_today, expected", [
    (7, 12, False, False),    # winter 08:05 Vienna -> too early
    (8, 12, False, True),     # winter 09:05 Vienna
    (7, 7, False, True),      # summer 09:05 Vienna
    (8, 7, True, False),      # summer 10:05 Vienna, already ran today
    (8, 12, True, False),     # delayed first run already ran today
])
def test_schedule_gate(utc_hour, month, runs_today, expected):
    now = datetime(2026, month, 15, utc_hour, 5, tzinfo=timezone.utc)
    runs = {"jobs": {}}
    if runs_today:
        state.record_run(runs, "romania", "Romania", {"started": now.replace(hour=utc_hour - 1).isoformat(),
                                                      "trigger": "schedule", "status": "ok"}, 10)
    assert scan.should_run(now, runs, {"run_hour_vienna": 9}, forced=False) is expected
    assert scan.should_run(now, runs, {"run_hour_vienna": 9}, forced=True) is True


def test_scheduled_run_skips_without_touching_anything():
    env = dict(ENV, FORCE_RUN="0")
    code, mail, ebay, runs = run(ITEMS, env=env, now=datetime(2026, 12, 18, 7, 5, tzinfo=timezone.utc))
    assert code == 0 and ebay.searches == [] and runs == {"jobs": {}}


def test_logs_never_show_secrets(caplog):
    run(ITEMS)
    run(ITEMS, token_status=401)
    for secret in ("a@x", "b@x", "S", "T"):
        assert f" {secret} " not in caplog.text and f"'{secret}'" not in caplog.text


def test_listing_in_the_overlap_window_is_not_emailed_twice():
    late = [listing(1, "Rumänien 1932 Mi.Nr. 303-307 postfrisch **", 5.5, created="2026-12-18T07:30:00.000Z")]
    _, mail, _, _ = run(late)
    assert len(mail.sent) == 1
    _, mail, _, _ = run(late, now=datetime(2026, 12, 19, 8, 5, tzinfo=timezone.utc))   # still newer than cutoff
    assert mail.sent == []


def test_non_euro_price_never_matches():
    usd = listing(1, "Rumänien 1932 Mi.Nr. 303-307 postfrisch **", 5.5)
    usd["price"]["currency"] = "USD"
    _, mail, _, runs = run([usd])
    assert mail.sent == [] and runs["jobs"]["romania"]["runs"][0]["checked"] == 1


def test_manual_run_does_not_block_the_scheduled_run():
    now = datetime(2026, 12, 15, 8, 5, tzinfo=timezone.utc)
    runs = {"jobs": {}}
    state.record_run(runs, "romania", "Romania", {"started": "2026-12-15T07:30:00+00:00",
                                                  "trigger": "manual", "status": "ok"}, 10)
    assert scan.should_run(now, runs, {"run_hour_vienna": 9}, forced=False) is True


def test_theme_jobs_end_to_end_one_email_each_grouped_by_theme():
    both = listing(20, "Ungarn 1964 Satz **", 2.0)                   # in both categories, no theme word
    items = {"47169": [],
             "139790": [listing(21, "Ungarn 1966 Fußball-WM Satz **", 3.0), both,
                        listing(22, "Nordkorea Fußball Satz **", 1.0),
                        listing(26, "Brasilien 1970 Pelé Satz **", 2.5)],      # category is enough
             "162069": [listing(23, "DDR Olympia 1972 Block **", 4.5), both]}
    code, mail, _, runs = run(items)
    subjects = [s for s, _ in mail.sent]
    assert subjects == ["[STAMPS] Motifs: Football + Olympic Games: 4 new match(es)"]
    html = mail.sent[0][1]
    assert html.index(">Olympics</td>") < html.index("itm/20") < html.index("itm/23") \
        < html.index(">Football</td>") < html.index("itm/26") < html.index("itm/21")
    assert "itm/22" not in html and "cheapest first" in html
    assert runs["jobs"]["motifs"]["runs"][0]["entries"] is None
    assert "europe" not in runs["jobs"]


def test_wanted_rows_are_searched_in_the_country_category_and_the_lists_are_never_written():
    from sslib import catalogue
    catalogue.CATALOGUE_DIR.mkdir()
    lst = catalogue.CATALOGUE_DIR / "belgien.csv"
    text = ("michel;title;price;michel_price;max_price;wanted\n"
            "2814;Football;;12.00;;yes\n"               # 25 % = 3.00
            "2900;Sport;;;;yes\n"                       # wanted, but no price at all
            "3000-3004;Football;;;;\n")                 # not wanted
    lst.write_text(text, encoding="utf-8")
    (catalogue.CATALOGUE_DIR / "bosnien.csv").write_text(   # Bosnia: Europe category + "Bosnien"
        "michel;title;price;michel_price;max_price;wanted\n459;Football;;3.60;;yes\n", encoding="utf-8")
    (catalogue.CATALOGUE_DIR / "ungarn.csv").write_text(    # wanted, but Hungary has no category yet
        "michel;title;price;michel_price;max_price;wanted\n100;Football;;3.60;;yes\n", encoding="utf-8")
    new = "2026-12-18T07:00:00.000Z"
    items = {"47169": [listing(38, "Mi. 2814 ** Fußball", 1.0, created=new)],   # Romania category: not Belgium
             "4744": [listing(33, "Belgien Mi. 2814 ** Fußball", 2.9, created=new),
                      listing(34, "Belgien Mi. 2814 * Falz", 1.0, created=new),
                      listing(35, "Mi. 2814 postfrisch", 3.0, created=new),             # no country word: ok
                      listing(36, "Belgien Mi. 3000-3004 ** Fußball", 9.0, created=new),
                      listing(41, "Belgium Mi. 2814 mint", 2.0, created=new),           # "mint" counts
                      listing(42, "Belgium Mi. 2814 MNH Sheet of 5", 2.0, created=new),  # a sheet
                      listing(37, "Belgien Mi. 2814 **", 3.01, created=new)],          # above max
             "4742": [listing(39, "Bosnien Mi. 459 ** Fußball", 1.0, created=new),
                      listing(40, "Bosnien Mi. 2814 **", 1.0, created=new)]}            # 2814 is Belgian
    _, mail, ebay, runs = run(items)
    assert lst.read_text(encoding="utf-8") == text                          # never written
    assert ("4744", "(postfrisch, MNH, mint, ungebraucht)") in ebay.searches
    assert ("4742", "Bosnien (postfrisch, MNH, mint, ungebraucht)") in ebay.searches
    wanted = [h for s, h in mail.sent if s.startswith("[STAMPS] Wanted")]
    assert len(wanted) == 1 and "itm/33" in wanted[0] and "itm/35" in wanted[0] and "itm/41" in wanted[0]
    assert all(f"itm/{i}" not in wanted[0] for i in (34, 36, 37, 38, 40, 42))
    assert "itm/39" in wanted[0] and "Bosnia and Herzegovina 459" in wanted[0]
    assert "Belgium 2814 · Football · Michel 12.00 € · max 3.00 €" in wanted[0]
    r = runs["jobs"]["wanted"]["runs"][0]
    assert r["entries"] == 2 and r["status"] == "error"
    assert "2900: no max_price and no michel_price" in r["error"]
    assert "ungarn.csv: no eBay category_id" in r["error"] and "bosnien" not in r["error"]
    assert json.loads(catalogue.SUMMARY_F.read_text())["countries"] == [
        {"country": "Belgium", "file": "belgien.csv", "sets": 3, "wanted": 2},
        {"country": "Bosnia and Herzegovina", "file": "bosnien.csv", "sets": 1, "wanted": 1},
        {"country": "Hungary", "file": "ungarn.csv", "sets": 1, "wanted": 1}]


def test_failed_health_email_is_tried_again_next_run():
    run(ITEMS, token_status=401)
    _, mail, _, _ = run(ITEMS, token_status=401, mail=Mail(ok=False))        # warning due, e-mail fails
    assert [s for s, _ in mail.sent] == ["[STAMPS HEALTH] 6 problem(s)"]
    assert json.loads(health.HEALTH_F.read_text())["alerted"] == {}
    _, mail, _, _ = run(ITEMS, token_status=401)                              # sent now
    assert [s for s, _ in mail.sent] == ["[STAMPS HEALTH] 6 problem(s)"]
    assert set(json.loads(health.HEALTH_F.read_text())["alerted"]) == {
        "romania:error", "motifs:error", "newer:error", "olympic:error", "football:error", "wwf:error"}
    _, mail, _, _ = run(ITEMS, token_status=401)                              # and only once
    assert mail.sent == []


def test_job_setting_runs_only_that_job():
    env = dict(ENV, JOB="motifs")
    code, mail, ebay, runs = run(ITEMS, env=env)
    assert code == 0 and {c for c, _ in ebay.searches} == {"139790", "162069"}
    assert set(runs["jobs"]) == {"motifs"} and mail.sent == []          # Romania's matches: not this job
    code, _, ebay, _ = run(ITEMS, env=dict(ENV, JOB="nonsense"))
    assert code == 2 and ebay.searches == []


def test_once_a_day_is_per_job():
    sched = dict(ENV, FORCE_RUN="0")
    run(ITEMS, env=dict(sched, JOB="romania"))                                # 09:05 Vienna
    later = datetime(2026, 12, 18, 8, 20, tzinfo=timezone.utc)               # 09:20 Vienna
    _, _, ebay, runs = run(ITEMS, env=dict(sched, JOB="motifs"), now=later)
    assert {c for c, _ in ebay.searches} == {"139790", "162069"}             # Romania's run does not block it
    _, _, ebay, _ = run(ITEMS, env=dict(sched, JOB="romania"), now=later)
    assert ebay.searches == []                                               # Romania already ran today


def test_state_of_a_removed_job_is_dropped_and_other_jobs_are_kept():
    old = {"started": "2026-12-17T08:05:00+00:00", "trigger": "schedule", "status": "ok"}
    problem = {"key": "europe:error", "scope": "europe", "message": "broken"}
    state.save_runs({"jobs": {"europe": {"label": "Europe", "runs": [old]},
                              "motifs": {"label": "Motifs", "runs": [old]}}}, state.RUNS_F)
    state.save_sent({"europe": {"x": "2026-12-17"}, "motifs": {"y": "2026-12-17"}}, state.SENT_F)
    health.HEALTH_F.write_text(json.dumps({"scopes": {"europe": [problem], "motifs": []},
                                           "streak": {"europe:error": 2}}), encoding="utf-8")
    _, _, _, runs = run([], env=dict(ENV, JOB="romania"))             # another job's workflow cleans up
    assert set(runs["jobs"]) == {"romania", "motifs"} and runs["jobs"]["motifs"]["runs"] == [old]
    assert state.load_sent(state.SENT_F) == {"motifs": {"y": "2026-12-17"}, "romania": {}}
    data = json.loads(health.HEALTH_F.read_text())
    assert set(data["scopes"]) == {"romania", "motifs"} and "europe:error" not in data["streak"]


def test_newer_job_end_to_end():
    from sslib import newer
    newer.OWNED_DIR.mkdir()
    lst = newer.OWNED_DIR / "belgien.csv"
    lst.write_text("michel;year;title\n4600-4603;;\n", encoding="utf-8")
    old = "2026-10-01T07:00:00.000Z"
    items = {"4744": [listing(50, "Belgien 2018 Fußball Mi. 4800-4803 postfrisch", 4.0, created=old),
                      listing(51, "Belgien 2016 Fußball Mi. 4600-4603 postfrisch", 4.0, created=old),    # owned
                      listing(52, "Belgien 2015 Fußball Satz postfrisch", 4.0, created=old),
                      listing(53, "Belgien 2017 Fußball Satz postfrisch", 2.0, created=old)]}
    env = dict(ENV, JOB="newer")
    seen = {"started": "2026-12-18T07:00:00+00:00", "trigger": "manual", "status": "ok"}
    state.save_runs({"jobs": {"newer": {"label": "x", "runs": [dict(seen, countries=["belgien:2015:by-year"])]}}}, state.RUNS_F)
    _, mail, _, runs = run(items, env=env)                    # rules changed: old listings are read again
    [(subject, html)] = mail.sent
    assert subject.endswith("2 new match(es)") and "itm/51" not in html and "itm/52" not in html
    assert html.index(">Belgium</td>") < html.index("itm/50") < html.index("please check</td>") < html.index("itm/53")
    assert "at or under 5.00" in html
    assert runs["jobs"]["newer"]["runs"][0]["searched"] == ["belgien:2015:by-year:themes"]
    assert lst.read_text(encoding="utf-8") == "michel;year;title\n4600-4603;;\n"      # never written

    assert "Football · 2018 · Michel 4800-4803" in html
    items["4744"].append(listing(54, "Belgien 2019 Fußball Satz postfrisch", 2.0, created=old))
    _, mail, _, runs = run(items, env=env)                    # now only listings since the last run
    assert mail.sent == [] and runs["jobs"]["newer"]["runs"][0]["checked"] == 0


def test_only_the_last_ok_run_counts_as_searched():
    runs = {"jobs": {"newer": {"runs": [{"status": "error", "countries": ["a:1"]}, {"status": "ok", "countries": ["b:2"]}]}}}
    assert state.already_searched(runs, "newer") == ["b:2"] and state.already_searched({}, "newer") == []


def test_wanted_new_row_is_searched_once_in_all_listings_already_online():
    from sslib import catalogue
    catalogue.CATALOGUE_DIR.mkdir()
    lst = catalogue.CATALOGUE_DIR / "belgien.csv"
    head = "michel;year;title;price;michel_price;max_price;wanted\n"
    lst.write_text(head + "2814;1998;Football;;2.00;;yes\n;2024;Olympic Games;;14.40;12.24;yes\n", encoding="utf-8")
    env, q = dict(ENV, JOB="wanted"), "(postfrisch, MNH, mint, ungebraucht)"
    old = "2026-10-01T07:00:00.000Z"
    items = {"4744": [listing(60, "Belgien 2016 Block 206 postfrisch", 6.0, created=old)]}
    _, _, ebay, runs = run(items, env=env)
    assert ebay.searches == [("4744", q), ("4744", f"2814 {q}")]               # no number: not searched
    assert runs["jobs"]["wanted"]["runs"][0]["status"] == "ok"
    _, _, ebay, _ = run(items, env=env)
    assert ebay.searches == [("4744", q)]                                      # known row: new listings only

    with lst.open("a", encoding="utf-8") as f:
        f.write("Block 206;2016;Olympic Games Rio;;6.75;5.74;yes\n")
    _, mail, ebay, runs = run(items, env=env)
    assert ebay.searches == [("4744", q), ("4744", f"206 {q}")] and mail.sent == []      # 6.00 is above 5.74
    lst.write_text(lst.read_text(encoding="utf-8").replace("5.74", "6.10"), encoding="utf-8")
    _, mail, ebay, runs = run(items, env=env)                                  # higher max price: again
    assert ebay.searches[1:] == [("4744", f"206 {q}")] and len(mail.sent) == 1 and "itm/60" in mail.sent[0][1]
    first, *older = runs["jobs"]["wanted"]["runs"]
    assert first["searched"] == ["belgien:2814:1.00", "belgien:Block 206:6.10"]
    assert len(older) == 3 and not any("searched" in r for r in older)         # the log stays small


def test_searched_list_is_kept_when_a_later_run_fails_and_old_name_is_read():
    runs = {"jobs": {"wanted": {"label": "x", "runs": [{"status": "ok", "searched": ["a"]}]}}}
    state.record_run(runs, "wanted", "x", {"started": "s", "status": "email failed", "searched": ["a", "b"]}, 60)
    assert state.already_searched(runs, "wanted") == ["a"]
