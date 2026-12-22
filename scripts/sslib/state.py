"""state.py -- what each job already e-mailed (data/sent_items.json: job -> item id -> date) and the
run log for the dashboard (docs/data/runs.json). Per job, so a listing found by two jobs (e.g. a
wanted set that is also a cheap motif set) is in both e-mails, and each job sends it only once."""

from datetime import date, timedelta

from .core import DATA_DIR, DOCS_DATA_DIR, load_json, parse_utc, save_json, vienna

SENT_F = DATA_DIR / "sent_items.json"
RUNS_F = DOCS_DATA_DIR / "runs.json"


# -- listings already e-mailed: job -> {item id -> date first e-mailed} -------------------------
def load_sent(path=None) -> dict:
    data = load_json(path or SENT_F, {})
    if any(isinstance(v, str) for v in data.values()):          # first version: one flat list (Romania)
        data = {"romania": {k: v for k, v in data.items() if isinstance(v, str)}}
    return data


def mark_sent(sent: dict, item_ids, day: date) -> None:
    for i in item_ids:
        sent.setdefault(i, day.isoformat())


def prune_sent(sent: dict, today: date, keep_days: int) -> dict:
    oldest = (today - timedelta(days=keep_days)).isoformat()
    return {k: v for k, v in sent.items() if v >= oldest}


def save_sent(sent: dict, path=None) -> None:
    save_json(path or SENT_F, {job: dict(sorted(ids.items())) for job, ids in sorted(sent.items())})


def drop_removed_jobs(by_job: dict, names) -> None:
    """Forget jobs that are no longer in config/scanner.json (sent list, run log, health)."""
    for name in set(by_job) - set(names):
        del by_job[name]


# -- run log ------------------------------------------------------------------------------------
def load_runs(path=None) -> dict:
    return load_json(path or RUNS_F, {"jobs": {}})


def record_run(runs: dict, job: str, label: str, record: dict, keep: int) -> None:
    j = runs.setdefault("jobs", {}).setdefault(job, {"label": label, "runs": []})
    j["label"] = label
    if record.get("status") == "ok" and "searched" in record:      # only the newest list is needed
        for r in j["runs"]:
            r.pop("searched", None)
            r.pop("countries", None)
    j["runs"] = ([record] + j["runs"])[:keep]
    runs["updated"] = record["started"]


def save_runs(runs: dict, path=None) -> None:
    save_json(path or RUNS_F, runs)


def cutoff_for(runs: dict, job: str, margin_minutes: int):
    """Listings created before this are not new. From the last run that searched AND e-mailed
    without error, so a failed run's listings are looked at again. None = first run."""
    for r in (runs.get("jobs", {}).get(job) or {}).get("runs", []):
        if r.get("status") == "ok":
            started = parse_utc(r.get("started"))
            if started:
                return started - timedelta(minutes=margin_minutes)
    return None


def already_searched(runs: dict, job: str) -> list:
    """What the last run without error had searched in all listings online: countries with their year
    (job "newer"), rows with their max price (job "wanted")."""
    for r in (runs.get("jobs", {}).get(job) or {}).get("runs", []):
        if r.get("status") == "ok":
            return r.get("searched") or r.get("countries", [])      # "countries": name until 22 Dec 2026
    return []


def scheduled_run_today(runs: dict, today_vienna: date, jobs=None) -> bool:
    """Did a scheduled run of one of `jobs` (None = any job) already happen today?"""
    for name, j in runs.get("jobs", {}).items():
        if jobs is not None and name not in jobs:
            continue
        for r in j.get("runs", []):
            started = parse_utc(r.get("started"))
            if r.get("trigger") == "schedule" and started and vienna(started).date() == today_vienna:
                return True
    return False
