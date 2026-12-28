"""scan.py -- one run (GitHub Actions: romania and stickers daily, the others on request with FORCE_RUN=1).

One workflow per job: JOB=romania / motifs / wanted / newer / olympic / football / wwf / wwf_delcampe / olympic_delcampe / football_delcampe / romania_delcampe / stickers runs only that job
(no JOB = all stamp jobs on eBay).
For the job(s) in config/scanner.json: search ebay.at (wwf_delcampe: read delcampe.net; stickers: also ebay.it), match new listings against the job's want
list, e-mail the matches (no e-mail when there are none), record the run for the dashboard.
YEARS=1946-1960 (only olympic_delcampe and football_delcampe): the sets issued in these years; empty = all.
SEND_AGAIN=1 (only the jobs on Delcampe and stickers): e-mail everything that matches now, also what was e-mailed before.
SELLER=link (only stickers and the jobs on Delcampe): one e-mail with everything this seller has for the owner; normal runs are not changed by it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sslib.catalogue import save_summary  # noqa: E402
from sslib.core import load_config, log, now_utc, vienna  # noqa: E402
from sslib.ebay_api import ALL_OFFERS, EbayError, get_token, search_new  # noqa: E402
from sslib.health import (drop_removed_scopes, job_issues, mark_alerted, notify_issues,  # noqa: E402
                          update_health)
from sslib.html_email import matches_html  # noqa: E402
from sslib.notify import send_email  # noqa: E402
from sslib.scanner import scan_job  # noqa: E402
from sslib.sticker_job import Ebay  # noqa: E402
from sslib.delcampe_olympic import read_years  # noqa: E402
from sslib.delcampe_seller import delcampe_seller_run  # noqa: E402
from sslib.sticker_seller import seller_run  # noqa: E402
from sslib.state import (already_searched, cutoff_for, drop_removed_jobs, load_runs, load_sent, mark_sent, prune_sent,  # noqa: E402
                         record_run, save_runs, save_sent, scheduled_run_today)


BY_YEARS = ("delcampe_olympic", "delcampe_football")
NO_EBAY = ("delcampe", *BY_YEARS, "delcampe_romania")                        # these jobs read delcampe.net
ONLY_BY_NAME = (*NO_EBAY, "stickers")


def should_run(now, runs: dict, cfg: dict, forced: bool, jobs=None) -> bool:
    """Each workflow fires twice a day (summer / winter time); only the first run at or after
    09:00 Vienna time works, and only once a day per job."""
    if forced:
        return True
    v = vienna(now)
    return v.hour >= cfg["run_hour_vienna"] and not scheduled_run_today(runs, v.date(), jobs)


def run_job(job: dict, cfg: dict, search, sent: dict, runs: dict, now, trigger: str,
            sender, again: bool = False) -> dict:
    cutoff = cutoff_for(runs, job["name"], cfg["new_listing_margin_minutes"])
    log.info(f"[{job['name']}] new listings since: {cutoff.isoformat() if cutoff else 'first run (all)'}")
    try:
        result = scan_job(dict(job, seen=already_searched(runs, job["name"])), cfg, search, {} if again else sent, cutoff)
    except Exception as e:                      # keep the other jobs and the run log going
        result = {"entries": 0, "checked": 0, "matches": [], "errors": [f"{type(e).__name__}: {e}"[:200]],
                  "totals": {}, "queries": []}
    status = "error" if result["errors"] else "ok"
    sent.update((i, vienna(now).date().isoformat()) for i in result.get("online", []))     # still for sale: not new again later
    if result["matches"]:
        subject = f"[STAMPS] {result.get('label', job['label'])}: {len(result['matches'])} new match(es)"
        note = (f"Mint sets at or under {job['max_eur']:.2f} €, cheapest first."
                if job["type"] in ("theme", "newer")
                else "" if job["type"] == "delcampe" else f"Sets with a price first, then those without one, up to {job['unpriced_max_eur']:.2f} €."
                + (f" Only listings up to {job['email_max_eur']:.2f} €." if job.get("email_max_eur") else "")
                if job["type"] == "sets" else "Prices at or under your max price.")
        note = ("Everything again, also offers e-mailed before. " if again else "") + (result.get("note") or note)
        html = matches_html(result.get("label", job["label"]), result["matches"], vienna(now).strftime("%d.%m.%Y %H:%M"), note,
                            result.get("site") or ("delcampe.net" if job["type"] == "delcampe" else "ebay.at"))
        if sender(subject, html, cfg):
            mark_sent(sent, [m["item_id"] for m in result["matches"]], vienna(now).date())
        else:
            status = "email failed"
    if status != "email failed" and result.get("after_mail"):
        result.pop("after_mail")()
    extra = {"searched": result["seen"]} if result.get("seen") is not None else {}
    record_run(runs, job["name"], job["label"], {
        "started": now.isoformat(timespec="seconds"), "trigger": trigger, "status": status,
        "entries": result["entries"], "checked": result["checked"], "matches": len(result["matches"]),
        "error": "; ".join(result["errors"])[:300], **extra}, cfg["keep_runs"])
    newly = update_health(job["name"], job_issues(job["name"], job["label"], result), cfg, sender,
                          today=vienna(now).date(), notify=False)
    return dict(result, status=status, health=newly)


def main(now=None, env=None, session=None, sender=None) -> int:
    env = os.environ if env is None else env
    now = now or now_utc()
    sender = sender or send_email
    cfg = load_config(env=env)
    forced = env.get("FORCE_RUN") == "1"
    wanted_jobs = [j.strip() for j in env.get("JOB", "").split(",") if j.strip()]
    unknown = sorted(set(wanted_jobs) - {j["name"] for j in cfg["jobs"]})
    if unknown:
        log.error(f"Unknown job(s) in JOB: {', '.join(unknown)}")
        return 2
    jobs = [j for j in cfg["jobs"] if (j["name"] in wanted_jobs if wanted_jobs else j["type"] not in ONLY_BY_NAME)]
    years = read_years(env.get("YEARS", ""))
    if years is None:
        log.error("YEARS: write it like 1946-1960 or 1952")
        return 2
    if env.get("SELLER", "").strip() and [j["type"] for j in jobs] == ["stickers"]:
        return seller_run(env["SELLER"], jobs[0], cfg, env, now, session, sender)
    if env.get("SELLER", "").strip() and len(jobs) == 1 and jobs[0]["type"] in NO_EBAY:
        return delcampe_seller_run(env["SELLER"], dict(jobs[0], years=years), cfg, now, session, sender)
    runs = load_runs()
    if not should_run(now, runs, cfg, forced, [j["name"] for j in jobs]):
        log.info("Not a run time (before 09:00 Vienna, or today's run is done) - nothing to do")
        return 0
    sent = load_sent()
    names = [j["name"] for j in cfg["jobs"]]              # all jobs, not only this workflow's
    drop_removed_jobs(sent, names)
    drop_removed_jobs(runs.get("jobs", {}), names)
    drop_removed_scopes(names)
    token, token_error = None, None
    try:
        if any(j["type"] not in NO_EBAY for j in jobs):
            token = get_token(env.get("EBAY_CLIENT_ID", ""), env.get("EBAY_CLIENT_SECRET", ""), session)
    except EbayError as e:
        token_error = str(e)

    failed, problems = False, []
    for job in jobs:
        def search(q, category, cutoff, _job=job["name"], _pages=job.get("max_pages", cfg["max_pages"]),
                   _more={"filter": ALL_OFFERS} if job.get("auctions") else {}):
            if token_error:
                raise EbayError(token_error)
            return search_new(token, q, category, dict(cfg, max_pages=_pages, **_more), cutoff, session, _job)
        source = session if job["type"] in NO_EBAY else Ebay(token, token_error, cfg, session) if job["type"] == "stickers" else search
        again = env.get("SEND_AGAIN") == "1" and job["type"] in ONLY_BY_NAME
        if job["type"] in (*BY_YEARS, "delcampe_romania"):
            job = dict(job, years=years, again=again, now=now)
        res = run_job(job, cfg, source, sent.setdefault(job["name"], {}), runs, now, "manual" if forced else "schedule", sender,
                      again=again)
        failed |= res["status"] != "ok"
        problems += res["health"]
    if problems:
        if notify_issues(problems, cfg, sender):                 # one e-mail for all jobs
            mark_alerted([i["key"] for i in problems], vienna(now).date())

    keep = {j["name"]: j.get("keep_sent_days") for j in cfg["jobs"]}
    save_sent({name: prune_sent(ids, vienna(now).date(), keep.get(name) or cfg["keep_sent_days"]) for name, ids in sent.items()})
    save_runs(runs)
    save_summary(now.isoformat(timespec="seconds"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
