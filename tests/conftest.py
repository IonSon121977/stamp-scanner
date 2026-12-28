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
    from sslib import catalogue, delcampe_football, delcampe_olympic, delcampe_romania, health, newer, state
    monkeypatch.setattr(catalogue, "CATALOGUE_DIR", tmp_path / "catalogue")
    monkeypatch.setattr(catalogue, "SUMMARY_F", tmp_path / "catalogue.json")
    monkeypatch.setattr(newer, "OWNED_DIR", tmp_path / "owned")
    monkeypatch.setattr(state, "SENT_F", tmp_path / "sent_items.json")
    monkeypatch.setattr(state, "RUNS_F", tmp_path / "runs.json")
    monkeypatch.setattr(delcampe_olympic, "READ_F", tmp_path / "olympic_delcampe.json")
    monkeypatch.setattr(delcampe_football, "READ_F", tmp_path / "football_delcampe.json")
    monkeypatch.setattr(delcampe_romania, "READ_F", tmp_path / "romania_delcampe.json")
    monkeypatch.setattr(health, "HEALTH_F", tmp_path / "health.json")


# -- the owner's lists change all the time: tests of the program use these fixed ones instead ------
SET_HEAD = "wanted;country;year;michel;imperforate;title;type;stamps;nominal_eur;michel_price;price_from;max_price;check\n"
FIXED_LISTS = {
    "olympic": "yes;Germany (Bund);1960;332-335;;Rome;set;4;;3.00;kosel.com;;\n",
    "football": "yes;Albania;1973;1648-1655;;World Cup Germany 1974;set;8;;4.50;;;\n",
    "wwf": "yes;Sierra Leone;1983;713-716;;Chimpanzee;set;4;;12.00;WWF list;;\n",
    "football_delcampe": "yes;Albania;1970;1418A-1424A;;World Cup Mexico;set;7;;8.00;;;\n",
    "olympic_delcampe": "yes;Monaco;1948;339-347;;Olympic Games London;set;9;;30.00;;;\n",
    "wwf_delcampe": "yes;Sierra Leone;1983;713-716;;Chimpanzee;set;4;;12.00;WWF list;;\n"}

FIXED_STICKERS = "wanted;album;number;type;team;name;important;max_price\n" + "".join(f"{row}\n" for row in (
    "yes;Euro 84;17;Poster;;Poster Final;;", "yes;Euro 84;23;Stadium;;Stade Velodrome;;", "yes;Euro 84;25;Stadium;;Parc des Princes;;", "yes;Euro 84;36;Badge;France;Badge (gold);;", "yes;Euro 84;48;Player;France;Michel Platini;yes;", "no;Euro 84;65;Player;Denmark;Morten Olsen;;",
    "no;Euro 84;75;Player;Denmark;Jesper Olsen;;", "yes;Euro 84;96;Player;Belgium;Rene Verheyen;;", "yes;Euro 84;114;Player;Yugoslavia;Miodrag Jesic;;",
    "no;Mexico 86;12;Past World Cup;;World Cup 1970;;", "yes;Mexico 86;36;Badge;Italy;Badge (shiny);;", "yes;Mexico 86;50;Player;Italy;Paolo Rossi;yes;", "yes;Mexico 86;84;Player;Argentina;Diego Armando Maradona;yes;",
    "yes;Mexico 86;85;Player;Argentina;Jorge Luis Burruchaga;;", "no;Mexico 86;86;Player;Argentina;Claudio Daniel Borghi;;", "yes;Mexico 86;94;Players (2);South Korea;Chung Jong Soo / Kim Pyung Suk;;",
    "yes;Mexico 86;110;Badge;Mexico;Badge (shiny);;", "no;Mexico 86;120;Player;Mexico;Miguel España;;", "no;Mexico 86;129;Team photo;Belgium;Team photo;;",
    "no;Mexico 86;240;Player;Brazil;Carlos;;", "yes;Mexico 86;274;Badge;Northern Ireland;Badge (shiny);;", "yes;Mexico 86;306;Player;West Germany;Rudi Völler;yes;4,50",
    "no;Mexico 86;323;Player;Uruguay;Carlos Aguilera;;", "no;Mexico 86;427;Player;Morocco;Abdelfettah Rhiati;;",
    "yes;Italia 90;14;City;;Napoli;;", "no;Italia 90;50;Player;Italy;Fernando De Napoli;;", "yes;Italia 90;128;Player;Argentina;Diego Armando Maradona;yes;", "no;Italia 90;96;Player;USA;Tony Meola;;",
    "yes;Italia 90;100;Player;USA;Jimmy Banks;;", "yes;Italia 90;106;Player;USA;John Stollmeyer;;", "yes;Italia 90;171;Badge;Cameroon;Badge;;",
    "no;Italia 90;208;Player;Brazil;Romario;;", "yes;Italia 90;420;Badge;Ireland;Badge;;", "no;Italia 90;448;Player;Egypt;Hossam Hassan;;"))


@pytest.fixture(autouse=True)
def _fixed_lists_in_whole_runs(tmp_path, monkeypatch):
    """scan.main reads these lists, never the owner's: an edited price or a removed set must not fail a test."""
    import scan
    from sslib import setlist
    from sslib.wantlist import import_excel, write_csv
    folder, load_config = tmp_path / "fixed_lists", scan.load_config
    folder.mkdir()
    for name, rows in FIXED_LISTS.items():
        (folder / f"{name}.csv").write_text(SET_HEAD + rows, encoding="utf-8")
    (folder / "stickers.csv").write_text(FIXED_STICKERS, encoding="utf-8")
    for name in ("romania", "romania_delcampe"):
        write_csv(import_excel(FIXTURES / "romania_sample.xls", "Romania")[0], folder / f"{name}.csv")
    (folder / "collection.csv").write_text("country;michel;perforation\n", encoding="utf-8")
    monkeypatch.setattr(setlist, "COLLECTION_F", folder / "collection.csv")

    def fixed_config(**k):
        cfg = load_config(**k)
        for job in cfg["jobs"]:
            for key in {"list", "wantlist"} & set(job):
                job[key] = str(folder / f"{job['name']}.csv")
        return cfg
    monkeypatch.setattr(scan, "load_config", fixed_config)


def price_readable(text: str) -> bool:
    """Empty, or a price the scanner can read: 25, 4.50, 4,50."""
    from sslib.catalogue import _num
    return not text.strip() or _num(text) is not None


def check_price_rules(sets: list, other_shops=0.8) -> None:
    """The owner's price rules on the real lists, whatever the prices in them are."""
    for s in sets:
        assert s.max_eur is None or s.max_eur >= 1.0, s
        if s.source in ("nominal", "price"):
            if s.source == "nominal":
                top = 0.8 * s.value
            elif s.price_from and s.price_from.lower() != "kosel.com":
                top = other_shops * s.value
            else:
                top = s.value if s.value < 2 else 0.25 * s.value
            assert s.max_eur == pytest.approx(max(1.0, top), abs=0.0051), s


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
