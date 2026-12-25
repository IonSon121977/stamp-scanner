"""Box "Only this seller" of the job "wwf_delcampe". The parts of the pages are like on the real site (25 Dec 2026)."""

import pytest

from conftest import ROOT, SET_HEAD
from sslib import delcampe, state
from sslib.delcampe_seller import member_on, typed_seller
from test_delcampe import JOB, Site, block, html_page, run

OFFER = "/en_GB/collectables/stamps/w-w-f/unused-stamps/solomon-islands-2002-mi-1062-1065-2701391948.html"
PAGE = ('<a href="https://www.delcampe.net/en_GB/collectables/user/profile/999-buyer" class="nickname">buyer</a>'
        '<a href="/en_GB/collectables/search?seller_ids%5B0%5D=107594" class="font-bold">See the shop</a>'
        '<a href="https://www.delcampe.net/en_GB/collectables/user/profile/107594-hanmart" class="nickname">hanmart</a>')
BOX = '<input type="checkbox" id="seller_ids_0" name="seller_ids[]" value="107594" checked="checked" />'
EMPTY = "<p>There are no items matching your search...</p>"
SHOP = "/en_GB/collectables/store/"


@pytest.mark.parametrize("typed, expected", [
    ("https://www.delcampe.net" + OFFER + "?x=1", ("", OFFER)), ("https://www.delcampe.net/en_GB/collectables/store/hanmart", ("", SHOP + "hanmart")),
    ("https://www.delcampe.net/de/sammlerobjekte/store/hanmart?a=1", ("", SHOP + "hanmart")), (" hanmart ", ("", SHOP + "hanmart")),
    ("https://www.delcampe.net/fr/collections/user/profile/107594-hanmart", ("107594", "")),
    ("https://www.delcampe.net/en_GB/collectables/search?seller_ids%5B0%5D=107594", ("107594", "")),
    ("https://evil.example/store/hanmart", ("", "")), ("https://www.delcampe.net.evil.example/x-1.html", ("", "")), ("two words", ("", "")),
    ("https://www.delcampe.net/en_GB/", ("", "")), ("", ("", ""))])
def test_what_can_be_typed(typed, expected):
    assert typed_seller(typed) == expected


def test_the_seller_on_a_page():
    assert member_on(PAGE) == ("107594", "hanmart") and member_on(BOX) == ("107594", "") and member_on("<html></html>") == ("", "")


class Shop(Site):
    """The pages of one seller, and the page of an offer or shop."""
    page, box, status = PAGE, BOX, 200

    def get(self, url, params=None, headers=None, timeout=None):
        if params:
            assert params.pop("seller_ids[]") == "107594"
        if url.endswith(OFFER) or SHOP in url:
            self.asked.append(url)
            return type("R", (), {"status_code": self.status, "text": self.page, "url": url})()
        r = super().get(url, params, headers, timeout)
        if params:
            r.text += self.box
        return r


def shop(*blocks, last=1):
    return Shop([html_page(blocks, last)])


@pytest.fixture(autouse=True)
def _pauses(monkeypatch):
    pauses = []
    monkeypatch.setattr(delcampe.time, "sleep", pauses.append)
    return pauses


def test_everything_of_the_seller_is_in_one_email(_pauses, caplog):
    caplog.set_level("INFO")
    run(Site([html_page([block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;1.00")])]))               # e-mailed by a normal run
    before = (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))
    _pauses.clear()
    site = shop(*(block(i, f"Sierra Leone 1983 WWF Mi 713-716 MNH no {i}", f"&euro;{i}.00") for i in range(1, 6)), block(9, "Fiji 1983 WWF Mi 1-4", "&euro;1.00"))
    code, [(subject, html)] = run(site, SELLER="https://www.delcampe.net" + OFFER)
    assert code == 0 and subject == "[STAMPS] WWF sets from hanmart on Delcampe: 5 offer(s)"
    assert [i for i in (1, 2, 3, 4, 5, 9) if f"-{i}.html'" in html] == [1, 2, 3, 4, 5]                      # not only the 3 cheapest
    assert html.count("OVER YOUR LIMIT") == 2 and "2 offer(s) over your max price" in html                  # max 3.00
    assert "1 different sets of your list, together 1.00 € without shipping" in html and "delcampe.net, run" in html
    assert before == (state.SENT_F.read_text(encoding="utf-8"), state.RUNS_F.read_text(encoding="utf-8"))
    assert site.asked == ["robots.txt", delcampe.SITE + OFFER, "robots.txt", "eurofxref-daily.xml", 1] and _pauses == [5, 5]
    assert 'ONLY the WWF offers of "hanmart" (member 107594)' in caplog.text


def test_a_member_link_needs_no_extra_page():
    site = shop(block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;1.00"))
    code, [(subject, _)] = run(site, SELLER="https://www.delcampe.net/en_GB/collectables/user/profile/107594-hanmart")
    assert code == 0 and "from member 107594" in subject and len(site.asked) == 3


def test_a_seller_without_wwf_offers_still_gives_an_answer():
    code, [(subject, html)] = run(Shop([EMPTY]), SELLER="hanmart")
    assert code == 0 and subject.endswith(": 0 offer(s)") and "0 different sets" in html


def test_never_the_offers_of_others(caplog):
    site = shop(block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;1.00"))
    site.box = BOX.replace("107594", "5")
    assert run(site, SELLER="hanmart") == (1, []) and "not only from this seller" in caplog.text
    site = Shop(["<html>Are you a robot?</html>"])
    assert run(site, SELLER="hanmart") == (1, []) and "a page without offers" in caplog.text


def test_problems_are_said(caplog):
    assert run(Shop([EMPTY]), SELLER="two words") == (2, [])
    site = Shop([EMPTY])
    site.status = 404
    assert run(site, SELLER="hanmart") == (1, []) and "HTTP 404" in caplog.text and "link of one of the seller's offers" in caplog.text
    site = Shop([EMPTY])
    site.page = "<html></html>"
    assert run(site, SELLER="hanmart") == (1, []) and "no seller found" in caplog.text
    site = Shop([EMPTY], robots="User-agent: *\nDisallow: /en_GB/collectables/store/\n")
    assert run(site, SELLER="hanmart") == (1, []) and site.asked == ["robots.txt"] and "robots.txt does not allow" in caplog.text


def test_a_stopped_reading_is_said():
    site = Shop([html_page([block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;1.00")], 2), ""], {2: [403]})
    code, [(_, html)] = run(site, SELLER="hanmart")
    assert code == 1 and "NOT COMPLETE" in html


def test_an_empty_box_is_a_normal_run():
    code, [(subject, _)] = run(Site([html_page([block(1, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;1.00"), block(2, "Sierra Leone 1983 WWF Mi 713-716 MNH", "&euro;9.00")])]), SELLER=" ")
    assert subject == "[STAMPS] WWF sets on Delcampe: 1 new match(es)" and "wwf_delcampe" in state.RUNS_F.read_text(encoding="utf-8")


def test_the_box_in_the_workflow():
    wf = (ROOT / ".github" / "workflows" / "scan_wwf_delcampe.yml").read_text(encoding="utf-8")
    assert "      seller:\n" in wf and "SELLER:             ${{ inputs.seller }}\n" in wf and "inputs.seller" not in wf.split("run: python")[1]
    assert SET_HEAD and JOB["pause_seconds"] == 5


def test_every_page_of_the_seller_is_read():
    site = Shop([html_page([block(i, "Sierra Leone 1983 WWF Mi 713-716 MNH", f"&euro;{i}0.00")], 3) for i in (1, 2, 3)])
    code, [(subject, _)] = run(site, SELLER="hanmart")                       # also what is far over every limit
    assert code == 0 and site.asked[-3:] == [1, 2, 3] and subject.endswith(": 3 offer(s)")
