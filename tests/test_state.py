from datetime import date

from sslib.html_email import matches_html
from sslib.state import mark_sent, prune_sent, record_run


def test_mark_sent_keeps_first_date_and_prune_drops_old():
    sent = {"a": "2026-01-01"}
    mark_sent(sent, ["a", "b"], date(2026, 12, 18))
    assert sent == {"a": "2026-01-01", "b": "2026-12-18"}
    assert prune_sent(sent, date(2026, 12, 18), 120) == {"b": "2026-12-18"}
    assert prune_sent({"c": "2026-08-20"}, date(2026, 12, 18), 120) == {"c": "2026-08-20"}


def test_run_log_newest_first_and_capped():
    runs = {"jobs": {}}
    for i in range(5):
        record_run(runs, "romania", "Romania", {"started": f"2026-12-1{i}T08:05:00+00:00"}, keep=3)
    starts = [r["started"][:10] for r in runs["jobs"]["romania"]["runs"]]
    assert starts == ["2026-12-14", "2026-12-13", "2026-12-12"]
    assert runs["updated"] == "2026-12-14T08:05:00+00:00"


def test_email_escapes_seller_text():
    m = {"title": "<script>x</script> Mi 418 **", "url": "https://www.ebay.at/itm/1?a=1&b=2", "price": 5.0,
         "buying": "Buy it now", "end": "2026-12-25T18:00:00.000Z",
         "hits": ["418 · Efigia <b> · max 5.00 €"]}
    html = matches_html("Romania", [m], "18.12.2026 09:05", "note")
    assert "<script>" not in html and "&lt;script&gt;" in html and "Efigia &lt;b&gt;" in html
    assert "a=1&amp;b=2" in html and "25.12.2026 19:00" in html      # end time in Vienna time


def test_sent_file_per_job_and_first_version_is_read(tmp_path):
    from sslib.state import load_sent, save_sent
    f = tmp_path / "s.json"
    f.write_text('{"v1|1|0": "2026-12-18"}', encoding="utf-8")
    assert load_sent(f) == {"romania": {"v1|1|0": "2026-12-18"}}
    save_sent({"europe": {"b": "2026-12-18", "a": "2026-12-17"}, "romania": {}}, f)
    assert load_sent(f) == {"europe": {"a": "2026-12-17", "b": "2026-12-18"}, "romania": {}}


def test_michel_price_text_for_the_email():
    from dataclasses import replace

    from sslib.scanner import michel_eur
    from sslib.wantlist import Entry
    e = Entry("Romania", "418", 418, 418, "", "", "", "Efigia", 20.0, 5.0, "list")
    assert michel_eur(e) == "Michel 20.00 €"
    assert michel_eur(replace(e, michel_eur=None)) == "Michel price -"
    assert michel_eur(replace(e, michel_eur=0.0)) == "Michel 0.00 €"
