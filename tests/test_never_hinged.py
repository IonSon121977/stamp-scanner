"""Owner, 23 Dec 2026: "mint never hinged" is unused, the word "hinged" in it must not throw the listing out."""

import json

import pytest

from conftest import ROOT
from sslib.scanner import theme_words
from sslib.theme import compile_rules

CFG = json.loads((ROOT / "config" / "scanner.json").read_text(encoding="utf-8"))
USED = {"theme, newer and sets jobs": compile_rules(CFG).used, "wanted job": theme_words(CFG).used}


@pytest.mark.parametrize("job", USED)
@pytest.mark.parametrize("words, used", [
    ("mint never hinged", False), ("Mint Never-Hinged", False), ("mint not hinged", False), ("mint non hinged", False), ("mint unhinged", False),
    ("postfrisch ohne Falz", False), ("postfrisch falzlos", False), ("** MNH", False),
    ("mint hinged", True), ("mint lightly hinged", True), ("ungebraucht mit Falz", True), ("* Falzrest", True), ("mint MH", True),
    ("used", True), ("gestempelt", True), ("never hinged FDC", True), ("some never hinged, some hinged", True), ("ohne Falz, gestempelt", True)])
def test_never_hinged_is_not_hinged(job, words, used):
    assert (USED[job].search(f"Albanien 1990 WWF Mi. 2423-2426 {words}") is not None) is used
