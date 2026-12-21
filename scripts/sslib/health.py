"""health.py -- tells you when the eBay search silently goes bad (idea from Portfolio-Manager).

After each job the scanner calls update_health(job, issues, cfg). Issues are written to
docs/data/health.json (shown on the dashboard) and e-mailed ONCE per problem, and only when it
is seen in 2 runs in a row, so one eBay hiccup does not send mail. A problem that disappears is
forgotten, so it alerts again if it comes back.
"""

from datetime import date, datetime, timezone
from html import escape

from .core import DOCS_DATA_DIR, load_json, log, save_json
from .state import drop_removed_jobs

HEALTH_F = DOCS_DATA_DIR / "health.json"
PERSIST_RUNS = 2


def issue(key: str, scope: str, message: str) -> dict:
    return {"key": key, "scope": scope, "message": message}


def job_issues(job: str, label: str, result: dict) -> list:
    out = [issue(f"{job}:error", job, f"{label}: {e}") for e in result["errors"][:1]]
    if not result["errors"] and result["queries"] and all(t == 0 for t in result["totals"].values()):
        out.append(issue(f"{job}:no-results", job,
                         f"{label}: eBay returned 0 listings for every search ({', '.join(result['queries'])})"))
    return out


def update_health(scope: str, issues: list, cfg: dict, sender=None, path=None, today: date = None,
                  notify: bool = True) -> list:
    """Record this run's issues for `scope`, e-mail newly persistent ones (notify=False: the caller
    e-mails them, so several jobs give one e-mail, then calls mark_alerted). A problem counts as
    e-mailed only when the e-mail was really sent, so a failed e-mail is tried again next run.
    Returns the newly persistent ones."""
    path = path or HEALTH_F
    today_s = (today or date.today()).isoformat()
    data = load_json(path, {})
    scopes, streak = data.get("scopes", {}), data.get("streak", {})
    alerted, first_seen = data.get("alerted", {}), data.get("first_seen", {})

    scopes[scope] = issues
    this_run = {i["key"] for i in issues}
    current = {i["key"] for lst in scopes.values() for i in lst}
    streak = {k: streak.get(k, 0) + (1 if k in this_run else 0) for k in current}
    alerted = {k: v for k, v in alerted.items() if k in current}
    first_seen = {k: first_seen.get(k, today_s) for k in current}

    newly = [i for i in issues if streak.get(i["key"], 0) >= PERSIST_RUNS and i["key"] not in alerted]
    if newly and notify and notify_issues(newly, cfg, sender):
        for i in newly:
            alerted[i["key"]] = today_s
    for lst in scopes.values():
        for i in lst:
            i["since"] = first_seen[i["key"]]

    save_json(path, {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "scopes": scopes, "streak": streak, "alerted": alerted, "first_seen": first_seen})
    if issues:
        log.warning(f"  HEALTH [{scope}]: " + "; ".join(i["message"] for i in issues))
    else:
        log.info(f"  HEALTH [{scope}]: ok")
    return newly


def drop_removed_scopes(names, path=None) -> None:
    """Forget the problems of jobs that are no longer in config/scanner.json."""
    path = path or HEALTH_F
    data = load_json(path, {})
    if set(data.get("scopes", {})) - set(names):
        drop_removed_jobs(data["scopes"], names)     # update_health then drops their streak / alerts
        save_json(path, data)


def mark_alerted(keys: list, today: date = None, path=None) -> None:
    """Remember that these problems were e-mailed (after the caller's e-mail went out)."""
    path = path or HEALTH_F
    data = load_json(path, {})
    alerted = data.setdefault("alerted", {})
    for k in keys:
        alerted[k] = (today or date.today()).isoformat()
    save_json(path, data)


def notify_issues(issues: list, cfg: dict, sender=None) -> bool:
    from .html_email import BASE
    from .notify import send_email
    sender = sender or send_email
    rows = "".join(f"<li style='margin:6px 0'>{escape(i['message'])}</li>" for i in issues)
    html = (f"<div style='{BASE}'><h1 style='font-size:20px;color:#FFBF00;margin:0 0 12px'>"
            f"Stamp scanner health warning</h1><ul style='padding-left:18px'>{rows}</ul>"
            f"<p style='color:#7d8fa8;font-size:11px'>You get this once per problem; it re-arms "
            f"when the problem has gone away.</p></div>")
    return bool(sender(f"[STAMPS HEALTH] {len(issues)} problem(s)", html, cfg))
