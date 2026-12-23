"""html_email.py -- the HTML of the "new matches" e-mail."""

from html import escape

from .core import parse_utc, vienna

BASE = ("font-family:Arial,Helvetica,sans-serif;background:#0f1724;color:#f0f2f5;"
        "padding:20px;max-width:760px")


def _when(text: str) -> str:
    dt = parse_utc(text)
    return vienna(dt).strftime("%d.%m.%Y %H:%M") if dt else "-"


def matches_html(label: str, matches: list, run_label: str, max_note: str, site: str = "ebay.at") -> str:
    """matches: listing rows (scanner.listing_row); a row with a new "theme" starts a section;
    "end" None = the site shows no end date in its lists."""
    rows, theme = [], None
    for m in matches:
        if m.get("theme") and m["theme"] != theme:
            theme = m["theme"]
            rows.append(f"<tr><td colspan='3' style='padding:14px 8px 4px;font-size:16px;color:#ffbf00'>"
                        f"{escape(theme)}</td></tr>")
        why = "<br>".join(escape(h) for h in m["hits"])
        rows.append(
            "<tr><td style='padding:8px;border-bottom:1px solid #26344a'>"
            f"<a href='{escape(m['url'], quote=True)}' style='color:#7cc4ff'>{escape(m['title'])}</a>"
            f"<div style='color:#9fb0c8;font-size:12px;margin-top:4px'>{why}</div></td>"
            f"<td style='padding:8px;border-bottom:1px solid #26344a;white-space:nowrap'>"
            f"<b>{m['price']:.2f} &euro;</b><br><span style='font-size:12px'>{escape(m['buying'])}</span></td>"
            f"<td style='padding:8px;border-bottom:1px solid #26344a;white-space:nowrap;font-size:12px'>"
            f"{'' if m['end'] is None else 'ends<br>' + _when(m['end'])}</td></tr>")
    return (f"<div style='{BASE}'><h1 style='font-size:20px;margin:0 0 6px'>{escape(label)}: "
            f"{len(matches)} new match(es)</h1><p style='color:#9fb0c8;margin:0 0 14px;font-size:12px'>"
            f"{escape(site)}, run {escape(run_label)} (Vienna time). {escape(max_note)}</p>"
            f"<table style='border-collapse:collapse;width:100%;color:#f0f2f5'>{''.join(rows)}</table></div>")
