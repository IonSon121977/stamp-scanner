from datetime import date

from sslib import health


def test_update_health_marks_alerted_only_when_the_email_went_out(tmp_path):
    f = tmp_path / "h.json"
    issue = [health.issue("x:error", "x", "broken")]
    health.update_health("x", issue, {}, sender=lambda *a: False, path=f, today=date(2026, 12, 1))
    assert health.update_health("x", issue, {}, sender=lambda *a: False, path=f, today=date(2026, 12, 2)) == issue
    sent = []
    health.update_health("x", issue, {}, sender=lambda *a: sent.append(a) or True, path=f, today=date(2026, 12, 3))
    assert len(sent) == 1
    health.update_health("x", issue, {}, sender=lambda *a: sent.append(a) or True, path=f, today=date(2026, 12, 4))
    assert len(sent) == 1
