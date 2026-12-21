import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_real_state_files(tmp_path, monkeypatch):
    """Tests must never write data/sent_items.json, data/catalogue/, docs/data/runs.json,
    docs/data/health.json or docs/data/catalogue.json."""
    from sslib import catalogue, health, newer, state
    monkeypatch.setattr(catalogue, "CATALOGUE_DIR", tmp_path / "catalogue")
    monkeypatch.setattr(catalogue, "SUMMARY_F", tmp_path / "catalogue.json")
    monkeypatch.setattr(newer, "OWNED_DIR", tmp_path / "owned")
    monkeypatch.setattr(state, "SENT_F", tmp_path / "sent_items.json")
    monkeypatch.setattr(state, "RUNS_F", tmp_path / "runs.json")
    monkeypatch.setattr(health, "HEALTH_F", tmp_path / "health.json")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Tests must not reach eBay or the mail server: every HTTP request and SMTP connection is
    refused and fails the test (the code under test often catches the error, so it is checked here)."""
    import smtplib

    import requests
    calls = []

    def refuse_http(self, method, url, *a, **k):
        calls.append(f"{method} {str(url)[:80]}")
        raise requests.ConnectionError("network access in a test")

    def refuse_smtp(*a, **k):
        calls.append("SMTP")
        raise OSError("SMTP in a test")
    monkeypatch.setattr(requests.Session, "request", refuse_http)
    monkeypatch.setattr(smtplib, "SMTP_SSL", refuse_smtp)
    monkeypatch.setattr(smtplib, "SMTP", refuse_smtp)
    monkeypatch.setattr("time.sleep", lambda s: None)
    yield
    assert not calls, "test used the network (stub it): " + ", ".join(sorted(set(calls)))
