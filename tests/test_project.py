"""Project rules: small modules, workflows wired correctly, dashboard reads the run log, no private data."""

import json
import re

from conftest import ROOT


def test_every_module_is_at_most_400_lines():
    big = {str(f.relative_to(ROOT)): n for f in (ROOT / "scripts").rglob("*.py")
           if (n := len(f.read_text(encoding="utf-8").splitlines())) > 400}
    assert not big, f"split these modules: {big}"


def test_scan_workflow():
    wf = (ROOT / ".github" / "workflows" / "scan.yml").read_text(encoding="utf-8")
    assert "cron: '5 7 * * *'" in wf and "cron: '5 8 * * *'" in wf
    assert "workflow_dispatch" in wf and "github.event_name == 'workflow_dispatch' && '1'" in wf
    for secret in ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "EMAIL_FROM", "EMAIL_PASSWORD", "EMAIL_TO"):
        assert f"secrets.{secret}" in wf
    assert "if: always()" in wf and "git add data/sent_items.json docs/data/" in wf
    assert "data/catalogue" not in wf and "data/wantlist" not in wf          # the owner's lists: never committed by the bot


def test_config_jobs_point_to_existing_want_lists():
    cfg = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
    assert cfg["marketplace"] == "EBAY_AT" and cfg["run_hour_vienna"] == 9
    jobs = {j["name"]: j for j in cfg["jobs"]}
    assert set(jobs) == {"romania", "motifs", "europe", "wanted"}
    assert jobs["wanted"]["type"] == "catalogue_wanted" and jobs["wanted"]["category_ids"] == "4742"
    assert cfg["theme_rules"]["theme_order"] == ["Olympics", "Football"]
    assert not any("catalogue" in j or "email_themes" in j for j in cfg["jobs"])
    assert [s["category_ids"] for s in jobs["romania"]["searches"]] == ["47169"]
    assert [(s["theme"], s["category_ids"]) for s in jobs["motifs"]["searches"]] == [
        ("Football", "139790"), ("Olympics", "162069")]
    assert [s["category_ids"] for s in jobs["europe"]["searches"]] == ["4742"]
    assert jobs["motifs"]["limit"] == {"per_theme": 50} and jobs["europe"]["limit"] == {"total": 100}
    assert jobs["motifs"]["max_eur"] == jobs["europe"]["max_eur"] == 5.0
    assert jobs["motifs"]["exclude_countries"] is True and jobs["europe"]["exclude_countries"] is False
    for job in cfg["jobs"]:
        if job["type"] == "wantlist":
            assert (ROOT / job["wantlist"]).is_file() and job["country_words"]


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
