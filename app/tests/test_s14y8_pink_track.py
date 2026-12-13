"""S14y8: the lecturer's pink board as a sim track (x_pink) and the car as measured on it (real_pink)."""
import numpy as np
import pytest

from app.sim import track_gen
from app.sim.referee import Referee
from app.sim.track_gen import render_paper
from app.sim.vehicle import CarParams, Vehicle, car_yaml_path


@pytest.fixture(scope="module")
def pink():
    return track_gen.get_track("x_pink")


def test_real_size_and_direction_b(pink):
    """100 x 70 cm board, about 3.06 m a lap, clockwise, start going up the long left side."""
    assert pink.length == pytest.approx(3.06, abs=0.1)
    x0, y0, x1, y1 = pink.board.rect
    assert (x1 - x0, y1 - y0) == (0.70, 1.00)
    for p in (pink.xy, *pink.lines, *pink.dashes):
        assert (p >= 0).all() and (p[:, 0] <= x1).all() and (p[:, 1] <= y1).all()
    assert pink.kappa.sum() * track_gen.DS == pytest.approx(-2 * np.pi, abs=0.05)
    x, _, psi = pink.pose_at(0.0)
    assert x < 0.15 and np.sin(psi) > 0.99
    steps = np.hypot(*(np.roll(pink.xy, -1, 0) - pink.xy).T)
    assert np.abs(steps - track_gen.DS).max() < 1e-3


def test_fixed_scale_holdout():
    a, b = track_gen.get_track("x_pink", lane_w=0.045), track_gen.get_track("x_pink", lane_w=0.06)
    assert np.array_equal(a.xy, b.xy) and a.holdout and "x_pink" in track_gen.HOLDOUT_IDS


def test_two_right_u_turns_and_two_left_bends(pink):
    turn = {n: np.degrees(pink.kappa[int(a * 100):int(b * 100)].sum() * track_gen.DS)
            for n, a, b in track_gen.SPOTS["x_pink"]}
    for n in ("top-right U", "bottom-right U"):
        assert turn[n] == pytest.approx(-180, abs=12)
    for n in ("left bend 1", "left bend 2"):
        assert turn[n] == pytest.approx(90, abs=12)


def test_width_is_per_side(pink):
    j = 100
    wl, wr = pink.side_w_s[j]
    lat, w = pink.lateral_many(np.array([pink.xy[j] + 0.03 * pink.right[j], pink.xy[j] - 0.03 * pink.right[j]]), j,
                               with_width=True)
    assert lat[0] > 0 > lat[1] and w == pytest.approx([wr, wl], abs=0.002)
    home = track_gen.get_track("x_home")             # symmetric tracks: as before
    assert home.width_at(5, -0.01) == home.w_s[5] and home.width_at(5, 0.01) == home.w_s[5]


def test_render_shows_board_ink_and_floor(pink):
    ppm = 1000.0
    img, (lo, _) = render_paper(pink, px_per_m=ppm, seed=None)
    at = lambda p: img[int(img.shape[0] - (p[1] - lo[1]) * ppm), int((p[0] - lo[0]) * ppm)].astype(int)
    assert np.abs(at((0.30, 0.5)) - track_gen.BOARDS["x_pink"].palette["paper"]).max() <= 2
    assert np.abs(at((-0.05, 0.5)) - track_gen.BOARDS["x_pink"].palette["floor"]).max() <= 2
    for p in (pink.lines[0][40], pink.lines[1][40], pink.dashes[5].mean(0)):
        assert at(p).max() < 120


def test_lock_speed_loss():
    """On the pink board 16 % gives ~6.5 cm/s at full lock, more when straight; the other cars are unchanged."""
    car = CarParams.from_yaml(car_yaml_path("real_pink"))

    def steady(p, wheel):
        v = Vehicle(p)
        v.command(0.0, wheel, 16.0)
        for _ in range(800):
            v.step(0.01)
        return v.v
    assert 0.060 < steady(car, 100.0) < 0.070 and 0.060 < steady(car, 0.0) < 0.070
    assert steady(car, 50.0) == pytest.approx(0.092, abs=0.002)
    paper = CarParams.from_yaml(car_yaml_path("real_board"))
    assert steady(paper, 100.0) == pytest.approx(steady(paper, 50.0), abs=1e-4)


def test_car_circle_matches_the_phone_video():
    car = CarParams.from_yaml(car_yaml_path("real_pink"))
    for wheel, r_cm in ((100.0, 12.1), (0.0, 12.4)):
        v = Vehicle(car)
        v.command(0.0, wheel, 16.0)
        pts = []
        for i in range(2500):
            v.step(0.01)
            if i > 300:
                pts.append(v.point(car.wheelbase_m / 2))
        p = np.array(pts)
        c = (p.max(0) + p.min(0)) / 2
        assert 100 * np.hypot(*(p - c).T).mean() == pytest.approx(r_cm, abs=0.4)


def test_referee_exit_uses_the_width_of_that_side(pink):
    j = int(np.argmax(pink.side_w_s[:, 0] - pink.side_w_s[:, 1]))      # left lane much wider than the right one
    wl, wr = pink.side_w_s[j]
    assert wl - wr > 0.01
    car = CarParams.from_yaml(car_yaml_path("real_pink"))
    lat = (wl + wr) / 2 + 0.002

    def out(side):
        p = pink.xy[j] + side * lat * pink.right[j]
        v = Vehicle(car, *(p - car.wheelbase_m / 2 * np.array([np.cos(pink.psi[j]), np.sin(pink.psi[j])])), pink.psi[j])
        v2 = Referee(pink, v)
        v2.hint = j
        return abs(v2.track.project(p, j)[2]) > v2.track.width_at(j, side * lat)
    assert out(+1) and not out(-1)


def test_watch_counts_one_stop_and_puts_the_car_back(pink):
    from types import SimpleNamespace as NS

    from app.tools.pink_sim import HAND_S, Watch
    car = CarParams.from_yaml(car_yaml_path("real_pink"))
    s = 1.30
    x, y, psi = pink.pose_at(s)
    v = Vehicle(car, x - 0.03 * pink.right[130, 0], y - 0.03 * pink.right[130, 1], psi)
    sim = NS(ref=Referee(pink, v), veh=v, t=2.0)
    sim.ref.update(0.0)
    w = Watch()
    r = NS(track={"et_mode": "stop"})
    for k in range(int((HAND_S + 0.5) / 0.04)):
        sim.t = 2.0 + k * 0.04
        w(sim, None, r)
    assert len(w.stops) == 1 and w.stops[0]["spot"] == "top-right U" and 2 < w.stops[0]["out_cm"] < 4.5
    assert abs(pink.project(v.point(car.wheelbase_m / 2))[2]) < 0.005
