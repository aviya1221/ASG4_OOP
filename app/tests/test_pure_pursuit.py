"""Pure Pursuit controller and the PP/PD selector (stage 3b, S7)."""
from dataclasses import replace

import numpy as np
import pytest

from app.control.pd_image import PDImageController
from app.control.pure_pursuit import PurePursuit, PurePursuitConfig
from app.control.selector import ControllerSelector, SelectorConfig
from app.vision.bev import Sanity
from app.vision.lane_state import LaneState


def bev_state(poly=(0.0, 0.0, 0.0), conf=1.0, kappa=(0.0, 0.0, 0.0), space="bev") -> LaneState:
    p = np.asarray(poly, float)
    return LaneState(t=0.0, center_poly=p, left_poly=None, right_poly=None, lane_width=1.0,
                     lateral_err=float(np.polyval(p, 0.45)), heading_err=0.0,
                     curvature_ahead=np.asarray(kappa, float), visible=(True, True, True),
                     fallback_tier=0, confidence=conf, space=space)


def test_no_state_stops():
    c = PurePursuit().step(None, 0.0)
    assert (c.wheel, c.speed) == (50.0, 0.0)


def test_rejects_image_state():
    with pytest.raises(ValueError):
        PurePursuit().step(bev_state(space="image"), 0.0)


def test_straight_ahead():
    c = PurePursuit().step(bev_state(), 0.0)
    assert c.wheel == pytest.approx(50.0)
    assert c.speed > 0.0


@pytest.mark.parametrize("poly", [(0.0, 0.0, 0.3), (0.0, 0.2, 0.1), (0.15, 0.1, -0.2)])
def test_symmetric(poly):
    a = PurePursuit().step(bev_state(poly), 0.0)
    b = PurePursuit().step(bev_state(-np.asarray(poly)), 0.0)
    assert a.wheel - 50.0 == pytest.approx(50.0 - b.wheel)
    assert a.speed == pytest.approx(b.speed)


def test_centre_to_the_right_steers_right():
    assert PurePursuit().step(bev_state((0.0, 0.0, 0.3)), 0.0).wheel > 50.0
    assert PurePursuit().step(bev_state((0.3, 0.0, 0.0)), 0.0).wheel > 50.0   # bends right ahead


@pytest.mark.parametrize("off", [-20.0, -2.0, 2.0, 20.0])
def test_bounds(off):
    cfg = PurePursuitConfig(max_wheel_deflection=40.0)
    c = PurePursuit(cfg).step(bev_state((0.0, 0.0, off), kappa=(5.0, -5.0, 5.0)), 0.0)
    assert 10.0 <= c.wheel <= 90.0
    assert 0.0 <= c.speed <= 100.0


def test_curvature_and_error_slow_down():
    pp = PurePursuit()
    v0 = pp.step(bev_state(), 0.0).speed
    v_curve = PurePursuit().step(bev_state(kappa=(0.0, 0.5, 1.0)), 0.0).speed
    v_err = PurePursuit().step(bev_state((0.0, 0.0, 0.8)), 0.0).speed
    assert v_curve < v0 and v_err < v0


def test_near_bend_is_slower_than_far_bend():
    """Coast-down: the same curvature closer to the car allows less speed now."""
    near = PurePursuit().step(bev_state(kappa=(1.0, 0.0, 0.0)), 0.0).speed
    far = PurePursuit().step(bev_state(kappa=(0.0, 0.0, 1.0)), 0.0).speed
    assert near < far


def test_confidence_governor():
    assert PurePursuit().step(bev_state(conf=0.0), 0.0).speed == 0.0
    full = PurePursuit().step(bev_state(conf=1.0), 0.0).speed
    half = PurePursuit().step(bev_state(conf=0.275), 0.0).speed
    assert 0.0 < half < full


def test_speed_curve_inverse():
    pp = PurePursuit()
    for pct in (25.0, 40.0, 60.0, 100.0):
        assert pp.pct_of(pp.speed_of(pct)) == pytest.approx(pct)
    assert pp.speed_of(10.0) == 0.0 and pp.pct_of(0.0) == 0.0


def test_longer_lookahead_at_speed():
    pp = PurePursuit()
    s = bev_state((0.2, 0.0, 0.0))
    assert pp.goal(s, 6.0)[2] > pp.goal(s, 0.0)[2]


def test_latency_compensation():
    cfg = PurePursuitConfig(latency_s=0.1)
    s = bev_state((0.0, 0.0, 0.3))
    pp, ref = PurePursuit(cfg), PurePursuit()
    a, b = pp.step(s, 0.0), ref.step(s, 0.0)
    assert a.wheel == pytest.approx(b.wheel)        # first step: speed estimate 0, no prediction
    # the right turn just commanded will have moved the car towards the centre on the right
    # by the time the next command lands, so less steering is needed
    a, b = pp.step(s, 0.0), ref.step(s, 0.0)
    assert a.wheel < b.wheel
    # straight and centred, no turn in progress: nothing to compensate
    s0 = bev_state()
    pp = PurePursuit(cfg)
    pp.step(s0, 0.0)
    assert pp.step(s0, 0.0).wheel == pytest.approx(50.0)


def test_config_from_yaml(tmp_path):
    f = tmp_path / "pp.yaml"
    f.write_text("L0: 2.0\nspeed_curve: [[10, 0], [100, 5]]\n", encoding="utf-8")
    cfg = PurePursuitConfig.from_yaml(f)
    assert cfg.L0 == 2.0 and cfg.speed_curve == ((10.0, 0.0), (100.0, 5.0))
    f.write_text("nope: 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        PurePursuitConfig.from_yaml(f)


# ---------- selector ----------
def image_state() -> LaneState:
    return replace(bev_state(), center_poly=np.array([0.0, 0.0, 320.0]), lane_width=150.0,
                   lateral_err=0.0, space="image")


def selector(mode="pp"):
    return ControllerSelector(PDImageController(), PurePursuit(), SelectorConfig(mode=mode))


def test_selector_pd_mode_never_uses_pp():
    sel = selector("pd")
    r = sel.step(image_state(), bev_state(), Sanity(True), 0.0)
    assert r.active == "pd"


def test_selector_falls_back_and_recovers():
    sel = selector()
    ok, bad, none = Sanity(True), Sanity(False), Sanity(None)
    assert sel.step(image_state(), bev_state(), ok, 0.0).active == "pp"
    for i in range(20):
        sel.step(image_state(), bev_state(), none, 0.0)    # untestable: no change
    assert sel.trust == pytest.approx(1.0)
    seq = [sel.step(image_state(), bev_state(), bad, 0.0).active for _ in range(6)]
    assert seq[0] == "pp" and seq[-1] == "pd"
    assert sel.trust < sel.cfg.trust_off
    seq = [sel.step(image_state(), bev_state(), ok, 0.0).active for _ in range(10)]
    assert seq[0] == "pd" and seq[-1] == "pp"


def test_selector_without_bev_uses_pd():
    r = selector().step(image_state(), None, Sanity(None), 0.0)
    assert r.active == "pd"


def test_selector_needs_pp_for_pp_mode():
    with pytest.raises(ValueError):
        ControllerSelector(PDImageController(), None, SelectorConfig(mode="pp"))
    with pytest.raises(ValueError):
        ControllerSelector(PDImageController(), None, SelectorConfig(mode="mpc"))
