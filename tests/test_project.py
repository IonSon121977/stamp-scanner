"""Project rules: small modules, workflows wired correctly, dashboard reads the run log, no private data."""

import csv
import json
import re

from conftest import ROOT, price_readable


def test_every_module_is_at_most_400_lines():
    big = {str(f.relative_to(ROOT)): n for f in (ROOT / "scripts").rglob("*.py")
           if (n := len(f.read_text(encoding="utf-8").splitlines())) > 400}
    assert not big, f"split these modules: {big}"


ON_REQUEST = {"motifs", "wanted", "newer", "olympic", "football", "wwf"}       # by the owner, 24 Dec 2026: only romania and stickers run daily


def test_twelve_scan_workflows_one_per_job():
    wfdir = ROOT / ".github" / "workflows"
    assert sorted(p.name for p in wfdir.glob("scan*.yml")) == [
        "scan_football.yml", "scan_football_delcampe.yml", "scan_motifs.yml", "scan_newer.yml", "scan_olympic.yml", "scan_olympic_delcampe.yml", "scan_romania.yml", "scan_romania_delcampe.yml", "scan_stickers.yml", "scan_wanted.yml",
        "scan_wwf.yml", "scan_wwf_delcampe.yml"]
    for name, minute, hour in (("romania", 5, 7), ("motifs", 20, 7), ("wanted", 35, 7), ("newer", 50, 7), ("olympic", 5, 8),
                               ("football", 20, 8), ("wwf", 35, 8), ("stickers", 40, 7)):             # UTC
        wf = (wfdir / f"scan_{name}.yml").read_text(encoding="utf-8")
        assert f"JOB:                {name}\n" in wf
        assert f"cron: '{minute} {hour} * * *'" in wf and f"cron: '{minute} {hour + 1} * * *'" in wf
        active = [line.strip() for line in wf.splitlines() if not line.lstrip().startswith("#")]
        assert ("schedule:" in active) is (name not in ON_REQUEST) and sum("cron:" in x for x in active) == (0 if name in ON_REQUEST else 2)
        assert ("(on request)" in active[0]) is (name in ON_REQUEST) and "ref: ${{ github.ref_name }}" in wf          # newest state files
        assert "workflow_dispatch" in wf and "github.event_name == 'workflow_dispatch' && '1'" in wf
        assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf
        for secret in ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"):
            assert f"secrets.{secret}" in wf
        assert "if: always()" in wf and "git add data/sent_items.json docs/data/" in wf
        assert "data/catalogue" not in wf and "data/wantlist" not in wf and "data/owned" not in wf and "data/collection" not in wf and "data/olympic" not in wf and "data/football" not in wf and "data/wwf" not in wf and "data/stickers" not in wf     # the owner's lists: never committed


def test_delcampe_workflow_runs_on_request_without_ebay_keys():
    wf = (ROOT / ".github" / "workflows" / "scan_wwf_delcampe.yml").read_text(encoding="utf-8")
    assert "JOB:                wwf_delcampe\n" in wf
    active = [line.strip() for line in wf.splitlines() if not line.lstrip().startswith("#")]
    assert "schedule:" not in active and not any("cron:" in x for x in active) and "(on request)" in active[0]
    assert "send_again:" in active and "type: boolean" in active and "default: false" in active
    assert "SEND_AGAIN:         ${{ inputs.send_again && '1' || '0' }}" in active
    assert "EBAY" not in wf and "timeout-minutes: 30" in wf and "ref: ${{ github.ref_name }}" in wf
    assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf and "if: always()" in wf
    assert "git add data/sent_items.json docs/data/" in wf and "data/wwf" not in wf
    assert all(f"secrets.{s}" in wf for s in ("EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"))


def test_config_jobs_point_to_existing_want_lists():
    cfg = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
    assert cfg["marketplace"] == "EBAY_AT" and cfg["run_hour_vienna"] == 9
    jobs = {j["name"]: j for j in cfg["jobs"]}
    assert set(jobs) == {"romania", "motifs", "wanted", "newer", "olympic", "football", "wwf", "wwf_delcampe", "olympic_delcampe", "football_delcampe", "romania_delcampe", "stickers"}
    wwf = jobs["wwf"]
    assert all(wwf[k] == jobs["football"][k] for k in ("type", "category_ids", "query", "max_pages", "unpriced_max_eur", "worldwide"))
    assert wwf["price_share"] == 0.25 and wwf["match_by_year"] is True and wwf["search_words"] == ["WWF"] and "email_max_eur" not in wwf
    delcampe = jobs["wwf_delcampe"]
    assert all(delcampe[k] == wwf[k] for k in ("list", "price_share", "unpriced_max_eur", "nominal_share", "shop_shares"))
    assert (delcampe["type"], delcampe["per_set"], delcampe["pause_seconds"]) == ("delcampe", 3, 5)
    assert delcampe["category"] == "/en_GB/collectables/stamps/w-w-f/unused-stamps/"        # never the search pages
    assert not {"price_share", "match_by_year", "exclude_words"} & (set(jobs["football"]) | set(jobs["olympic"]))
    assert jobs["olympic"]["shop_shares"] == {"freestampcatalogue.com": 0.8}         # kosel.com: 25 % like Michel
    assert (jobs["olympic"]["category_ids"], jobs["olympic"]["nominal_share"], jobs["olympic"]["unpriced_max_eur"]) == ("260", 0.8, 5.0)
    same = ("type", "category_ids", "query", "max_pages", "nominal_share", "unpriced_max_eur")
    assert all(jobs["football"][k] == jobs["olympic"][k] for k in same)
    assert jobs["football"]["shop_shares"] == {"kosel.com": None, "other": 0.6} and jobs["football"]["email_max_eur"] == 6.0   # owner, 23 Dec 2026
    assert "email_max_eur" not in jobs["olympic"]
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


def test_committed_country_lists_are_readable_and_wanted_rows_have_a_price():
    """Rows typed in from the owner's Michel pages: every wanted row must be usable."""
    from sslib.catalogue import CATALOGUE_DIR, load_countries, wanted_entries
    countries = load_countries()
    real = ROOT / "data" / "catalogue"
    assert CATALOGUE_DIR != real                     # the test guard is active; read the real files here
    for f in real.glob("*.csv"):
        assert f.stem in countries, f"{f.name}: not a country in config/countries.json"
    entries, problems = wanted_entries(real, countries)
    assert problems == []
    assert all(e.max_eur >= 1.0 for rows in entries.values() for e in rows)
    for f in real.glob("*.csv"):
        with f.open(encoding="utf-8", newline="") as rows:
            for r in csv.DictReader(rows, delimiter=";"):
                assert all(price_readable(r[c]) for c in ("price", "michel_price", "max_price")), f"{f.name} {r['michel']}: price"


def test_every_committed_country_row_has_a_year_and_owned_lists_are_readable():
    from sslib.catalogue import load_countries, load_list
    from sslib.newer import load_owned
    for f in (ROOT / "data" / "catalogue").glob("*.csv"):
        for row in load_list(f).values():
            assert re.fullmatch(r"(18|19|20)\d\d", row["year"]), f"{f.name} {row['michel']}: no year"
    for f in (ROOT / "data" / "owned").glob("*.csv"):
        assert f.stem in load_countries() and f.read_text(encoding="utf-8").startswith("michel;")
        assert load_owned(f.stem, f.parent)[1] == []


def test_collection_list_can_be_used_by_a_job():
    """The owner's own collection (made from album photos): every row must be readable by the scanner's Michel parser."""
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
        assert price_readable(r["price_eur"]), f"{name}: price {r['price_eur']}"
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
