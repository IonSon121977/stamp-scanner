"""Project rules: small modules, workflows wired correctly, dashboard reads the run log, no private data."""

import json
import re

from conftest import ROOT


def test_every_module_is_at_most_400_lines():
    big = {str(f.relative_to(ROOT)): n for f in (ROOT / "scripts").rglob("*.py")
           if (n := len(f.read_text(encoding="utf-8").splitlines())) > 400}
    assert not big, f"split these modules: {big}"


def test_four_scan_workflows_one_per_job():
    wfdir = ROOT / ".github" / "workflows"
    assert sorted(p.name for p in wfdir.glob("scan*.yml")) == ["scan_motifs.yml", "scan_newer.yml", "scan_romania.yml", "scan_wanted.yml"]
    for name, minute in (("romania", 5), ("motifs", 20), ("wanted", 35), ("newer", 50)):     # 15 minutes apart
        wf = (wfdir / f"scan_{name}.yml").read_text(encoding="utf-8")
        assert f"JOB:                {name}\n" in wf
        assert f"cron: '{minute} 7 * * *'" in wf and f"cron: '{minute} 8 * * *'" in wf
        assert "workflow_dispatch" in wf and "github.event_name == 'workflow_dispatch' && '1'" in wf
        assert "group: stamp-scan-state" in wf and "cancel-in-progress: false" in wf
        for secret in ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"):
            assert f"secrets.{secret}" in wf
        assert "if: always()" in wf and "git add data/sent_items.json docs/data/" in wf
        assert "data/catalogue" not in wf and "data/wantlist" not in wf and "data/owned" not in wf     # the owner's lists: never committed


def test_config_jobs_point_to_existing_want_lists():
    cfg = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
    assert cfg["marketplace"] == "EBAY_AT" and cfg["run_hour_vienna"] == 9
    jobs = {j["name"]: j for j in cfg["jobs"]}
    assert set(jobs) == {"romania", "motifs", "wanted", "newer"}                 # Europe removed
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
    assert got["belgien"] == [("2814", 1.0), ("Block 70", 1.0)]          # 0.50 / 0.62 -> 1 EUR floor
    assert got["bosnien"] == [("446-447", 1.2), ("459", 1.0)]            # 0.90 -> 1 EUR floor
    assert [e.description for e in entries["belgien"]] == ["Football 1998", "Football 1998"]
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
