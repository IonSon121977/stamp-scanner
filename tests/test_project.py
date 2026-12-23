"""Project rules: small modules, workflows wired correctly, dashboard reads the run log, no private data."""

import json
import re

from conftest import ROOT


def test_every_module_is_at_most_400_lines():
    big = {str(f.relative_to(ROOT)): n for f in (ROOT / "scripts").rglob("*.py")
           if (n := len(f.read_text(encoding="utf-8").splitlines())) > 400}
    assert not big, f"split these modules: {big}"


PAUSED = {"motifs", "wanted", "newer"}          # by the owner, 22 Dec 2026: manual start only


def test_six_scan_workflows_one_per_job():
    wfdir = ROOT / ".github" / "workflows"
    assert sorted(p.name for p in wfdir.glob("scan*.yml")) == [
        "scan_football.yml", "scan_motifs.yml", "scan_newer.yml", "scan_olympic.yml", "scan_romania.yml", "scan_wanted.yml"]
    for name, minute, hour in (("romania", 5, 7), ("motifs", 20, 7), ("wanted", 35, 7), ("newer", 50, 7), ("olympic", 5, 8),
                               ("football", 20, 8)):             # UTC
        wf = (wfdir / f"scan_{name}.yml").read_text(encoding="utf-8")
        assert f"JOB:                {name}\n" in wf
        assert f"cron: '{minute} {hour} * * *'" in wf and f"cron: '{minute} {hour + 1} * * *'" in wf
        active = [line.strip() for line in wf.splitlines() if not line.lstrip().startswith("#")]
        assert ("schedule:" in active) is (name not in PAUSED) and sum("cron:" in x for x in active) == (0 if name in PAUSED else 2)
        assert ("(paused)" in active[0]) is (name in PAUSED)
        assert "workflow_dispatch" in wf and "github.event_name == 'workflow_dispatch' && '1'" in wf
        assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf
        for secret in ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"):
            assert f"secrets.{secret}" in wf
        assert "if: always()" in wf and "git add data/sent_items.json docs/data/" in wf
        assert "data/catalogue" not in wf and "data/wantlist" not in wf and "data/owned" not in wf and "data/collection" not in wf and "data/olympic" not in wf and "data/football" not in wf     # the owner's lists: never committed


def test_config_jobs_point_to_existing_want_lists():
    cfg = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
    assert cfg["marketplace"] == "EBAY_AT" and cfg["run_hour_vienna"] == 9
    jobs = {j["name"]: j for j in cfg["jobs"]}
    assert set(jobs) == {"romania", "motifs", "wanted", "newer", "olympic", "football"}
    assert jobs["olympic"]["shop_shares"] == {"freestampcatalogue.com": 0.8}         # kosel.com: 25 % like Michel
    assert (jobs["olympic"]["category_ids"], jobs["olympic"]["nominal_share"], jobs["olympic"]["unpriced_max_eur"]) == ("260", 0.8, 5.0)
    same = ("type", "category_ids", "query", "max_pages", "nominal_share", "shop_shares", "unpriced_max_eur")
    assert all(jobs["football"][k] == jobs["olympic"][k] for k in same)
    assert jobs["football"]["worldwide"] is True and "worldwide" not in jobs["olympic"]
    assert not [w for w in jobs["football"]["search_words"] if "olymp" in w.lower()]         # football only (owner, 23 Dec 2026)
    assert jobs["football"]["search_words"][0] == "Fußball"
    assert (ROOT / jobs["football"]["list"]).is_file() and (ROOT / jobs["olympic"]["list"]).is_file()
    assert jobs["romania"]["searches"] == [
        {"category_ids": "47169", "queries": ["(postfrisch, MNH, mint, ungebraucht, Falz)"]}]
    assert jobs["motifs"]["searches"] == [
        {"theme": "Football", "category_ids": "139790", "queries": ["(postfrisch, MNH, mint, ungebraucht)"]},
        {"theme": "Olympics", "category_ids": "162069", "queries": ["(postfrisch, MNH, mint, ungebraucht)"]}]
    assert jobs["wanted"]["type"] == "catalogue_wanted" and jobs["wanted"]["query"] == "(postfrisch, MNH, mint, ungebraucht)"
    assert jobs["newer"]["max_eur"] == 5.0 and jobs["newer"]["query"] == jobs["wanted"]["query"]
    assert cfg["theme_rules"]["theme_order"] == ["Olympics", "Football"]
    assert jobs["motifs"]["limit"] == {"per_theme": 50} and jobs["motifs"]["max_eur"] == 5.0
    assert jobs["motifs"]["exclude_countries"] is True
    assert (ROOT / jobs["romania"]["wantlist"]).is_file()


def test_country_categories():
    countries = json.loads((ROOT / "config" / "countries.json").read_text(encoding="utf-8"))["countries"]
    assert countries["rumaenien"]["category_id"] == "47169" and countries["belgien"]["category_id"] == "4744"
    assert {k: c["after_year"] for k, c in countries.items() if "after_year" in c} == {"belgien": 2015}
    assert countries["bosnien"] == {"label": "Bosnia and Herzegovina", "category_id": "4742", "search": "Bosnien"}
    assert all(set(c) - {"search", "after_year", "after_michel"} == {"label", "category_id"} for c in countries.values())


def test_dashboard_reads_run_log_and_health():
    page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert 'load("data/runs.json"' in page and 'load("data/health.json"' in page
    assert 'load("data/catalogue.json"' in page
    assert (ROOT / "docs" / ".nojekyll").exists()


def test_no_email_addresses_or_keys_in_repo_files():
    pattern = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
    allowed = {"stamp-scanner-bot@users.noreply.github.com"}
    for f in ROOT.rglob("*"):
        if f.is_file() and f.suffix in {".py", ".json", ".yml", ".html", ".md", ".csv", ".txt"} \
                and ".git" not in f.parts and "tests" not in f.parts:
            found = set(pattern.findall(f.read_text(encoding="utf-8"))) - allowed
            assert not found, f"{f.relative_to(ROOT)}: {found}"


def test_committed_country_lists_are_readable_and_wanted_rows_complete():
    """Rows typed in from the owner's Michel pages: every wanted row must be usable."""
    from sslib.catalogue import CATALOGUE_DIR, load_countries, wanted_entries
    countries = load_countries()
    real = ROOT / "data" / "catalogue"
    assert CATALOGUE_DIR != real                     # the test guard is active; read the real files here
    for f in real.glob("*.csv"):
        assert f.stem in countries, f"{f.name}: not a country in config/countries.json"
    entries, problems = wanted_entries(real, countries)
    assert problems == []
    got = {k: [(e.michel, e.max_eur) for e in v] for k, v in entries.items()}
    assert got["belgien"] == [("2814", 1.0), ("Block 70", 1.0),          # 0.50 / 0.62 -> 1 EUR floor
                              ("Block 206", 5.74), ("4825", 1.11), ("Block 246", 8.33), ("4979", 1.5),
                              ("5063", 1.81)]   # 85 % of nominal
    assert got["bosnien"] == [("446-447", 1.2), ("459", 1.0)]            # 0.90 -> 1 EUR floor
    assert [e.description for e in entries["belgien"]] == [
        "Football 1998", "Football 1998", "Olympic Games Rio 2016", "Football World Cup Russia 2018",
        "Olympic Games Antwerp 1920 (Iconic stamps) 2020", "Olympic Games Tokyo (Team Belgium 2020) 2020",
        "Olympic Games Tokyo 2021"]
    assert [e.description for e in entries["bosnien"]] == ["Football 2006", "Football 2006"]


def test_every_committed_country_row_has_a_year_and_owned_lists_are_readable():
    from sslib.catalogue import load_countries, load_list
    from sslib.newer import load_owned
    for f in (ROOT / "data" / "catalogue").glob("*.csv"):
        for row in load_list(f).values():
            assert re.fullmatch(r"(18|19|20)\d\d", row["year"]), f"{f.name} {row['michel']}: no year"
    for f in (ROOT / "data" / "owned").glob("*.csv"):
        assert f.stem in load_countries() and f.read_text(encoding="utf-8").startswith("michel;")
        assert load_owned(f.stem, f.parent)[1] == []


def test_euro_sets_cost_85_percent_of_the_nominal_value():
    """Owner's rule for sets with a nominal value in EUR; checks rows without a Michel number too."""
    import csv
    with (ROOT / "data" / "catalogue" / "belgien.csv").open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f, delimiter=";") if int(r["year"]) > 2015 and r["max_price"]]
    assert len(rows) == 9
    for r in rows:
        assert abs(float(r["max_price"]) - 0.85 * float(r["michel_price"])) < 0.0051, r["title"]


def test_collection_list_can_be_used_by_a_job():
    """The owner's own collection (made from album photos): every row must be readable by the scanner's Michel parser."""
    import csv
    from sslib.wantlist import parse_michel
    with (ROOT / "data" / "collection" / "my_collection.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        rows = list(reader)
    assert reader.fieldnames == ["country", "michel", "variant", "year", "title", "theme", "stamps", "perforation",
                                 "complete", "check", "price_eur", "price_from", "note"]
    assert rows
    seen = set()
    for r in rows:
        name = f"{r['country']} {r['michel']} {r['year']} {r['title']}"
        assert None not in r and None not in r.values(), f"{name}: wrong number of columns"
        assert r["country"] and r["title"] and re.fullmatch(r"(18|19|20)\d\d", r["year"]), name
        assert r["theme"] in {"Olympics", "Football", "Sport"} and r["perforation"] in {"perforated", "imperforate"}, name
        assert r["complete"] in {"yes", "no"} and r["check"] in {"yes", ""} and int(r["stamps"]) > 0, name
        assert re.fullmatch(r"((II?|III) )?[A-Za-z]|", r["variant"]), f"{name}: variant {r['variant']}"
        assert r["complete"] == "yes" or r["note"], f"{name}: say in the note what is missing"
        assert re.fullmatch(r"\d+\.\d\d|", r["price_eur"]), f"{name}: price {r['price_eur']}"
        assert bool(r["price_eur"]) == bool(r["price_from"]), f"{name}: a price needs its source, and the other way round"
        key = (r["country"], r["michel"] or r["title"], r["variant"], r["title"])
        assert key not in seen, f"{name}: twice in the list"
        seen.add(key)
        if not r["michel"]:
            continue                                           # number not known yet
        p = parse_michel(r["michel"])
        assert p and not p["variant"], f"{name}: number not readable (the letter goes in the column variant)"
        size = p["end"] - p["start"] + 1
        if p["kind"] != "Block":
            assert int(r["stamps"]) == size if r["complete"] == "yes" else int(r["stamps"]) < size, f"{name}: stamps"
