"""S14y5: board-check read-out on a saturated pink board. Coloured ink also by the detector's hue rule (a fixed
+60 S step read "ink none"), faint ink named with a warning, paper colour robust to a glare band near the car (it
read "white" with the pink paper as "red" ink), edge-of-the-pink-gate warning. Below paper S 60 nothing changes.
Texture: races/s14y3/pink_plastic.py (photo colours)."""
import sys
from pathlib import Path

import numpy as np
import pytest

from app.control.profiles import load_profiles
from app.vision.board_check import read_board, recommend

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "races" / "s14y3"))
from pink_plastic import BASE, Scene, hsv2bgr, render   # noqa: E402

BLUE150, BLUE122 = hsv2bgr(110, 150, 200), hsv2bgr(110, 122, 210)
PROFILES, DEFAULT = load_profiles()


def _read(**scene):
    img, _ = render(Scene(**scene))
    return recommend(read_board([img] * 3, BASE), PROFILES, DEFAULT)


def _has(r, text):
    return any(text in w for w in r.warnings)


@pytest.mark.parametrize("h", [170, 1, 10])
@pytest.mark.parametrize("s,ink,faint", [
    (80, BLUE122, False),                                   # the hue rule: 122 >= 80 + 30
    (110, BLUE150, False),
    (110, BLUE122, True),                                   # under paper S + 30: named, detector may miss it
    (140, BLUE150, True),
    (140, BLUE122, True),
])
def test_blue_ink_on_saturated_pink(h, s, ink, faint):
    r = _read(pink=(h, s, 235), ink=ink)
    assert (r.paper, r.ink, r.profile) == ("pink", "blue", "race_default")
    assert _has(r, "may not see it") == faint and not _has(r, "little ink")


@pytest.mark.parametrize("width", [1.0, 0.5])
def test_glossy_grey_ink_reads_black_with_a_warning(width):
    r = _read(ink=(140, 140, 140), ink_w=width)
    assert (r.paper, r.ink, r.profile) == ("pink", "black", "race_default") and _has(r, "faint dark ink")


def test_blank_pink_board_has_no_ink():
    r = _read(ink=None)
    assert r.paper == "pink" and r.ink == "none" and _has(r, "little ink")


@pytest.mark.parametrize("z,g", [(0.6, 0.7), (0.6, 0.95), (2.0, 0.95)])
def test_glare_band_keeps_the_board_pink(z, g):
    r = _read(glare=("rows", z, 0.3 if z < 1 else 0.6, g))
    assert (r.paper, r.ink, r.profile) == ("pink", "black", "race_default") and not r.warnings
    assert 65 <= r.paper_hsv[1] <= 90                       # the board's S 80, not the washed-out band's


def test_glare_with_blue_ink():
    r = _read(glare=("rows", 0.6, 0.3, 0.95), ink=BLUE122)
    assert (r.paper, r.ink) == ("pink", "blue")


@pytest.mark.parametrize("s,ink,want", [(80, BLUE122, "blue"), (110, BLUE150, "blue"), (140, BLUE122, "blue"),
                                        (110, (30, 30, 30), "black")])
def test_h14_board_reads_warm_with_the_right_ink(s, ink, want):
    r = _read(pink=(14, s, 235), ink=ink)
    assert (r.paper, r.ink, r.profile) == ("warm", want, "race_default") and _has(r, "edge of the pink range")


@pytest.mark.parametrize("h,warns", [(176, False), (1, False), (6, False), (11, True), (153, True)])
def test_edge_of_pink_warning(h, warns):
    assert _has(_read(pink=(h, 90, 235)), "edge of the pink range") == warns


def _patched(paper, patch, share):
    """Paper-only frame with a `patch`-coloured block over `share` of the width."""
    img = np.full((BASE.proc_h, BASE.proc_w, 3), paper, np.uint8)
    img[:, :int(share * BASE.proc_w)] = patch
    return img


def test_below_tint_s_the_hue_rule_is_off():
    """White board under the warm lamp (reads faint pink, S 45) with a bluish shadow (S 67): not blue ink."""
    r = read_board([_patched(hsv2bgr(170, 45, 135), hsv2bgr(110, 67, 107), 0.2)] * 3, BASE)
    assert r.paper == "pink" and r.ink == "none"


def test_red_object_on_a_bluish_white_board_is_not_a_glared_pink_board():
    r = read_board([_patched(hsv2bgr(105, 20, 180), hsv2bgr(175, 200, 150), 0.35)] * 3, BASE)
    assert r.paper == "white" and r.ink == "red"
