"""S14y6 pink-board block: the sequence, and every way it must stop the car."""
from __future__ import annotations

import csv
import json
import time

import numpy as np
import pytest

from app.tools import pink_block as P


class Car:
    """25 fps still picture; moves while driven (or always, `shaky`); `dead_after`: the video stops n s into a drive."""

    def __init__(self, shaky=False, dead_after=None):
        self.cmds, self.k, self.shaky, self.dead_after = [], 0, shaky, dead_after
        self.next, self.t_drive = time.perf_counter(), None
        self.img = np.random.default_rng(0).integers(0, 255, (90, 160, 3), np.uint8)

    def set_control(self, wheel, speed):
        self.cmds.append((time.perf_counter(), wheel, speed))
        if speed > 0 and self.t_drive is None:
            self.t_drive = time.perf_counter()

    def wait_frame(self, timeout=0.1):
        now = time.perf_counter()
        if self.dead_after is not None and self.t_drive and now - self.t_drive > self.dead_after:
            time.sleep(timeout)
            return False
        time.sleep(max(0.0, min(self.next - now, timeout)))
        return time.perf_counter() >= self.next

    def get_frame(self):
        self.next = time.perf_counter() + 0.04
        self.k += 1
        moving = self.shaky or self.cmds[-1][2] > 0
        return np.roll(self.img, 7 * self.k if moving else 0, axis=1), time.perf_counter(), self.k


class FakeUI:
    def __init__(self, abort=lambda: False):
        self.abort, self.titles = abort, []

    def show(self, title, sub="", speech=None, car=False):
        self.titles.append(title)

    def poll_abort(self):
        return self.abort()

    def poll_enter(self):
        return True


def _run(car, tmp_path, ui=None, drive_s=1.0):
    return P.Block(car, ui or FakeUI(), tmp_path, drive_s=drive_s).run(still_s=1.0, floor_s=0.4, lead=0.2)


def test_full_sequence_records_every_stage_and_drives_both_locks(tmp_path):
    car = Car()
    m = _run(car, tmp_path)
    assert [(s["stage"], s["result"]) for s in m["stages"]] == [(n, "done") for n in ("board", "floor", "left", "right")]
    assert not m["aborted"] and m["error"] is None
    assert {(w, s) for _, w, s in car.cmds if s > 0} == {(0.0, 16.0), (100.0, 16.0)}
    assert car.cmds[-1][1:] == (50.0, 0.0)
    rows = list(csv.DictReader(open(tmp_path / "left" / "telemetry.csv")))
    assert {r["wheel"] for r in rows if float(r["speed"]) > 0} == {"0.0"}
    assert json.loads((tmp_path / "left" / "summary.json").read_text())["result"] == "done"


def test_stop_key_ends_the_drive_at_once_and_drives_nothing_more(tmp_path):
    car = Car()
    ui = FakeUI(lambda: car.t_drive is not None and time.perf_counter() - car.t_drive > 0.3)
    m = _run(car, tmp_path, ui, drive_s=5.0)
    assert m["aborted"] and m["stages"][-1]["stage"] == "left" and m["stages"][-1]["result"] == "aborted"
    assert max(t for t, _, s in car.cmds if s > 0) - car.t_drive < 0.6
    assert car.cmds[-1][1:] == (50.0, 0.0)


def test_lost_video_stops_the_drive(tmp_path):
    car = Car(dead_after=0.3)
    P_block = P.Block(car, FakeUI(), tmp_path, drive_s=5.0)
    P_block._size = (160, 90)
    assert P_block.record("left", 5.0, 0.0, 16.0) == "video_lost"
    assert max(t for t, _, s in car.cmds if s > 0) - car.t_drive < 0.3 + P.VIDEO_LOST_S + 0.3


class OneEnter(FakeUI):
    """Presses Enter `n` times, then never again."""

    def __init__(self, n):
        super().__init__()
        self.n, self.asked = n, False

    def show(self, title, sub="", speech=None, car=False):
        super().show(title, sub, speech, car)
        self.asked = False

    def poll_enter(self):
        if not self.asked:                                     # the flush at the start of every wait
            self.asked = True
            return False
        self.n -= 1
        return self.n >= 0


def test_a_moving_car_is_not_driven_on_one_enter(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "WAIT_S", 0.5)
    car = Car(shaky=True)
    b = P.Block(car, OneEnter(1), tmp_path)
    b.drive("left", 0.0, "Left", "", "", 0.1)
    assert [s["result"] for s in b.stages] == ["skipped"] and b.stages[0]["motion"] > P.STILL_MAX
    assert not any(s > 0 for _, _, s in car.cmds)


def test_a_second_enter_drives_even_if_the_still_test_is_wrong(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "WAIT_S", 0.5)
    car = Car(shaky=True)
    b = P.Block(car, OneEnter(2), tmp_path, drive_s=0.5)
    b._size = (160, 90)
    b.drive("left", 0.0, "Left", "", "", 0.1)
    assert [s["result"] for s in b.stages] == ["done"] and any(s > 0 for _, _, s in car.cmds)


def test_no_video_drives_nothing(tmp_path, monkeypatch):
    car = Car()
    car.wait_frame = lambda timeout=0.1: False
    real = time.perf_counter
    monkeypatch.setattr(P.time, "perf_counter", lambda: real() * 1000)
    m = _run(car, tmp_path)
    assert "no video" in m["error"] and not any(s > 0 for _, _, s in car.cmds)


@pytest.mark.parametrize("speed", [0, -5, 26, 100])
def test_speed_is_limited(tmp_path, speed):
    with pytest.raises(ValueError):
        P.Block(Car(), FakeUI(), tmp_path, speed=speed)


def test_real_car_needs_a_stop_key():
    with pytest.raises(SystemExit):
        P.main(["172.16.11.1", "x.json", "--no-ui"])


# ---------------- the self-driven lap ----------------
class Pipe:
    """Asks for 80 % speed, steering 70; `fail_at`: raises on that step."""

    def __init__(self, fail_at=None, speed=80.0):
        self.n, self.fail_at, self.speed = 0, fail_at, speed

    def reset(self):
        pass

    def debug_fields(self):
        return ()

    def step(self, img, t):
        from types import SimpleNamespace as N
        self.n += 1
        if self.n == self.fail_at:
            raise RuntimeError("boom")
        return N(cmd=N(wheel=70.0, speed=self.speed, u=0.4, e_far=0.0), state=None, sanity=None, track=None, bev=None,
                 ms={"det": 1.0, "filt": 0.0, "ctrl": 0.0, "total": 1.0})


def _lap(car, tmp_path, pipe, ui=None, lap_s=1.0):
    return P.Block(car, ui or FakeUI(), tmp_path, drive_s=0.4, pipe=pipe, cap=20.0).run(
        still_s=1.0, floor_s=0.4, lead=0.2, lap_s=lap_s)


def test_lap_comes_after_the_board_and_is_capped(tmp_path):
    car = Car()
    m = _lap(car, tmp_path, Pipe())
    assert [(s["stage"], s["result"]) for s in m["stages"]] == [
        (n, "done") for n in ("board", "lap", "floor", "left", "right")]
    lap = [s for _, w, s in car.cmds if w == 70.0]
    assert max(lap) == 20.0 and lap[0] == 0.0                  # it looks first, standing, then drives
    rows = list(csv.DictReader(open(tmp_path / "lap" / "debug.csv")))
    assert rows[-30]["ms_detect"] == "1.0000"


def test_stop_key_in_the_lap_ends_only_the_lap(tmp_path):
    car = Car()
    ui = FakeUI(lambda: car.t_drive is not None and 0.3 < time.perf_counter() - car.t_drive < 0.8)   # a held key
    m = _lap(car, tmp_path, Pipe(), ui, lap_s=5.0)
    assert [s["stage"] for s in m["stages"]] == ["board", "lap", "floor", "left", "right"]
    assert m["stages"][1]["result"] == "stopped_by_key" and not m["aborted"]
    assert max(t for t, w, s in car.cmds if w == 70.0 and s > 0) - car.t_drive < 0.6


@pytest.mark.parametrize("pipe", [Pipe(fail_at=35), Pipe(speed=float("nan"))])
def test_a_pipeline_fault_stops_the_car_and_keeps_the_recording(tmp_path, pipe):
    car = Car()
    m = _lap(car, tmp_path, pipe, lap_s=3.0)
    assert m["stages"][1]["result"].startswith("error") and m["stages"][1]["frames"] > 0 or pipe.n == 1
    assert [s["stage"] for s in m["stages"]] == ["board", "lap", "floor", "left", "right"]
    k = max((i for i, c in enumerate(car.cmds) if c[1] == 70.0), default=0)
    assert car.cmds[k + 1][1:] == (50.0, 0.0)


def test_cap_is_limited(tmp_path):
    with pytest.raises(ValueError):
        P.Block(Car(), FakeUI(), tmp_path, cap=60.0)


def test_people_behind_the_board_do_not_block_a_drive(tmp_path):
    """Block of 2026-12-13: the car stood, but both circle stages were skipped (people move in the upper picture)."""
    class Busy(Car):
        def get_frame(self):
            img, t, k = super().get_frame()
            img = img.copy()
            img[:60] = np.roll(img[:60], 9 * k, axis=1)
            return img, t, k
    b = P.Block(Busy(), FakeUI(), tmp_path)
    b._set(50.0, 0.0)
    assert b.settle() and b.motion < 0.1


def test_only_the_chosen_stages_run(tmp_path):
    car = Car()
    m = P.Block(car, FakeUI(), tmp_path, drive_s=0.4).run(stages=("left", "right"))
    assert [s["stage"] for s in m["stages"]] == ["left", "right"]


def test_no_enter_means_no_drive(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "WAIT_S", 0.3)
    car, ui = Car(), FakeUI()
    ui.poll_enter = lambda: False
    m = P.Block(car, ui, tmp_path).run(stages=("left", "right"))
    assert [s["result"] for s in m["stages"]] == ["skipped", "skipped"]
    assert not any(s > 0 for _, _, s in car.cmds)


def test_unknown_stage_is_refused():
    with pytest.raises(SystemExit):
        P.main(["--sim", "--no-ui", "--stages", "circles"])
