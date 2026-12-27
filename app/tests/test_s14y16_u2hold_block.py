"""S14y16 trial drive (newcar_block --stages u2trial): what the log reader finds, what the block does after each kind of stop,
when the car is switched on (--wait-car), and the time left / end sound of a drive."""
from __future__ import annotations

import csv
import json
import threading
import time
from pathlib import Path

import pytest

from app.tests.test_s14y6_pink_block import Car, FakeUI, OneEnter, Pipe
from app.tools import newcar_block as N
from app.tools import pink_block as P

NAME = "lap_s14y10b_u2hold"


def bundle(d, spans, dt=0.04):
    """The log of a drive from (seconds, et_mode, et_turn, et_ext) spans."""
    d.mkdir(parents=True, exist_ok=True)
    t, k = 0.0, 0
    with open(d / "debug.csv", "w", newline="") as f:
        a = csv.writer(f)
        a.writerow(["time", "frame", "et_mode", "et_turn", "et_ext"])
        for dur, *row in (*spans, (1.0, "", "", "")):          # standing after the drive: no pipeline, empty debug
            for _ in range(round(dur / dt)):
                a.writerow([f"{t:.3f}", k, *row])
                t, k = t + dt, k + 1


STRAIGHT = (3.0, "pass", -1, 0)
U1 = [(1.6, "hold", 1, 0), STRAIGHT]
FOUND = [(2.0, "hold", 1, 0), (0.6, "hold", 1, 1), STRAIGHT]                    # the longer hold, then the lane again
RAN_OUT = [(2.0, "hold", 1, 0), (1.2, "hold", 1, 1), (2.0, "stop", 1, 0)]
OLD_STOP = [(2.0, "hold", 1, 0), (2.0, "stop", 1, 0)]                           # 2.0 s and no longer hold (weak last read)


def test_reader_tells_the_ends_of_the_longer_hold_apart(tmp_path):
    left = [(2.0, "hold", -1, 0), (1.0, "stop", -1, 0)]                         # a left run-out is not this rule's business
    bundle(tmp_path / "a", [STRAIGHT, *U1, *FOUND, *left, *U1, *RAN_OUT, *OLD_STOP, (2.0, "hold", 1, 0), (0.4, "hold", 1, 1)])
    r = N.long_holds(tmp_path / "a")
    assert [h["to"] for h in r["holds"]] == ["pass", "stop", "cut"]
    assert [h["past"] for h in r["holds"]] == pytest.approx([0.6, 1.2, 0.4], abs=0.05)
    assert r["holds"][-1]["before_end"] == 0.0 and len(r["run_outs"]) == 1
    assert set(r) == {"seconds", "holds", "run_outs"}          # no count of U2 passes: 13 on the screen, 9 on the video


class Script(FakeUI):
    """Enter on every screen, Space on the screens whose title starts with one of `stop_on`."""

    def __init__(self, *stop_on):
        super().__init__()
        self.stop_on = stop_on

    def poll_abort(self):
        return bool(self.titles) and self.titles[-1].startswith(self.stop_on) if self.stop_on else False


def trial(tmp_path, monkeypatch, drives, ui, dur=60.0):
    """The block with `lap` replaced by recorded drives [(result, spans)]; -> (meta, lap calls)."""
    b, calls = N.NewCarBlock(Car(), ui, tmp_path, laps=[("s14y10b_u2hold", Pipe())]), []

    def lap(left, name):
        res, spans = drives[len(calls)]
        calls.append((name, left()))
        b.stages.append({"stage": name, "result": res, "seconds": 5.0})
        if spans is not None:
            bundle(tmp_path / name, spans)
        return res
    monkeypatch.setattr(b, "lap", lap)
    monkeypatch.setattr(b, "pump_quiet", lambda dur: None)
    return b.run(lead=0.2, stages=("u2trial",), lap_s=dur), calls


def test_exit_right_after_a_longer_hold_ends_the_trial(tmp_path, monkeypatch):
    ui = Script("ההארכה פעלה ממש")
    m, calls = trial(tmp_path, monkeypatch, [("stopped_by_key", [STRAIGHT, *FOUND])], ui)
    assert len(calls) == 1 and m["trial"]["end"] == "ended_after_longer_hold" and not m["aborted"]
    assert m["trial"]["segments"][0]["near_stop"] and m["trial"]["longer_holds"] == 1
    json.dumps(m)                                              # what block.json gets


def test_exit_without_a_longer_hold_goes_on_with_the_time_left(tmp_path, monkeypatch):
    ui = Script()
    far = [*FOUND, (12.0, "pass", -1, 0)]                      # the longer hold was a lap ago
    m, calls = trial(tmp_path, monkeypatch, [("stopped_by_key", [*U1]), ("stopped_by_key", far), ("done", [STRAIGHT, *RAN_OUT])], ui)
    assert [n for n, _ in calls] == [NAME, NAME + "_2", NAME + "_3"]
    assert calls[0][1] == pytest.approx(60.0, abs=1.0) and calls[1][1] == pytest.approx(60 - 4.6, abs=1.0)
    t = m["trial"]
    assert [s.get("near_stop") for s in t["segments"]] == [False, False, None] and t["end"] == "time"
    assert (t["longer_holds"], t["back_in_lane"], t["ran_out_too"]) == (2, 1, 1)
    assert not any(x.startswith("ההארכה פעלה ממש") for x in ui.titles)


def test_no_longer_hold_at_all_is_shown_as_undecided(tmp_path, monkeypatch):
    ui = Script()
    m, _ = trial(tmp_path, monkeypatch, [("done", [*U1, *OLD_STOP])], ui)
    assert "ההארכה לא פעלה: אין הכרעה" in ui.titles
    assert m["trial"]["longer_holds"] == 0 and m["trial"]["run_outs_without_it"] == 1


def test_an_unreadable_log_is_treated_as_a_longer_hold(tmp_path, monkeypatch):
    ui = Script("הלוג לא נקרא")
    m, calls = trial(tmp_path, monkeypatch, [("stopped_by_key", None)], ui)
    assert len(calls) == 1 and m["trial"]["end"] == "ended_after_longer_hold" and "log_error" in m["trial"]["segments"][0]


def test_too_little_time_left_does_not_start_another_drive(tmp_path, monkeypatch):
    m, calls = trial(tmp_path, monkeypatch, [("stopped_by_key", [STRAIGHT, *U1])], Script(), dur=20.0)
    assert len(calls) == 1 and m["trial"]["end"] == "time"


def test_nothing_drives_after_the_time_of_the_block(tmp_path, monkeypatch):
    monkeypatch.setattr(N, "TRIAL_BLOCK_S", 0.0)
    m, calls = trial(tmp_path, monkeypatch, [("stopped_by_key", [*U1])], Script())
    assert [left for _, left in calls] == [0.0] and len(m["trial"]["segments"]) == 1


def test_no_enter_drives_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "WAIT_S", 0.3)
    car = Car()
    ui = OneEnter(0)
    ui.enabled = True
    m = N.NewCarBlock(car, ui, tmp_path, laps=[("s14y10b_u2hold", Pipe())]).run(lead=0.2, stages=("u2trial",), lap_s=5.0)
    assert m["trial"]["end"] == "no_enter" and not any(s > 0 for _, _, s in car.cmds)


def test_a_real_drive_is_recorded_stopped_by_space_and_left_neutral(tmp_path):
    """The whole way through Block.lap and the recorder, with the cap; Space 0.5 s into the drive, then Space to end."""
    car = Car()
    ui = FakeUI(lambda: car.t_drive is not None and time.perf_counter() - car.t_drive > 0.5)
    b = N.NewCarBlock(car, ui, tmp_path, laps=[("s14y10b_u2hold", Pipe())])
    m = b.run(lead=0.2, stages=("u2trial",), lap_s=20.0)
    assert m["stages"][0]["stage"] == NAME and m["stages"][0]["result"] == "stopped_by_key"
    assert m["trial"]["end"] in ("ended_by_operator", "ended_after_longer_hold") and len(m["trial"]["segments"]) == 1
    assert max(s for _, _, s in car.cmds) == N.LAP_CAP and car.cmds[-1][1:] == (50.0, 0.0)
    assert max(t for t, _, s in car.cmds if s > 0) - car.t_drive < 0.8


def test_the_wrong_profile_is_refused_before_the_wifi_hop(capsys):
    args = ["--check", "--stages", "u2trial", "--profile"]
    for bad in ("s14y10b", "s14y10b,s14y10b_u2hold", "no_such"):
        with pytest.raises(SystemExit) as e:
            N.main([*args, bad])
        assert e.value.code == 2
    assert N.main([*args, "s14y10b_u2hold"]) == 0 and "3.2" in capsys.readouterr().out


def test_space_on_the_summary_does_not_log_the_trial_as_aborted(tmp_path, monkeypatch):
    """2026-12-27: the press that closed the summary was read again on the last screen."""
    class Held(FakeUI):                                        # the key goes down on the summary and stays down for 0.4 s
        t = None

        def poll_abort(self):
            if self.t is None and self.titles[-1].startswith("ההארכה פעלה 1 פעמים"):
                self.t = time.perf_counter()
            return self.t is not None and time.perf_counter() - self.t < 0.4

    ui = Held()
    b = N.NewCarBlock(Car(), ui, tmp_path, laps=[("s14y10b_u2hold", Pipe())])

    def lap(left, name):
        bundle(tmp_path / name, FOUND)
        return "done"
    monkeypatch.setattr(b, "lap", lap)
    m = b.run(lead=0.2, stages=("u2trial",), lap_s=60.0)
    assert ui.t is not None and not m["aborted"] and m["trial"]["end"] == "time" and ui.titles[-1].startswith("סיימנו")


# ---------------- the time left and the end of a drive ----------------
class Clock(FakeUI):
    def __init__(self, abort=lambda: False):
        super().__init__(abort)
        self.left, self.beeps, self.subs = [], [], []

    def show(self, title, sub="", speech=None, car=False):
        super().show(title, sub, speech, car)
        self.subs.append(sub)

    def clock(self, left):
        self.left.append((time.perf_counter(), left))

    def beep(self):
        self.beeps.append(time.perf_counter())


def drive(tmp_path, car, ui, dur, pipe=None):
    b = P.Block(car, ui, tmp_path, pipe=pipe or Pipe(), cap=20.0)
    b._size, b.lead, b.settle = (160, 90), 0.2, lambda: True   # the still test has its own tests
    return b.lap(dur)


def test_the_screen_counts_down_and_the_end_is_heard(tmp_path):
    car, ui = Car(), Clock()
    assert drive(tmp_path, car, ui, lambda: 2.6) == "done"
    left = [x for _, x in ui.left]
    assert left[:3] == [3, 2, 1] and left[3:] in ([], [0]) and all(t >= car.t_drive for t, _ in ui.left)
    assert "0:02" in ui.titles[0]                              # the length, before Enter
    end = max(t for t, _, s in car.cmds if s > 0)
    assert len(ui.beeps) == 1 and 0.0 <= ui.beeps[0] - end < 0.3
    assert any(c[1:] == (50.0, 0.0) for c in car.cmds if end < c[0] <= ui.beeps[0])      # stopped first, then the sound


def test_a_stop_key_makes_no_end_sound(tmp_path):
    car = Car()
    ui = Clock(lambda: car.t_drive is not None and 0.3 < time.perf_counter() - car.t_drive < 0.6)
    assert drive(tmp_path, car, ui, 5.0) == "stopped_by_key" and not ui.beeps


@pytest.mark.parametrize("car, pipe, result", [(Car(), Pipe(fail_at=35), "error"), (Car(dead_after=0.3), Pipe(), "video_lost")])
def test_a_fault_and_a_lost_video_are_heard(tmp_path, car, pipe, result):
    ui = Clock()
    assert drive(tmp_path, car, ui, 5.0, pipe).startswith(result) and len(ui.beeps) == 1


def test_the_clock_is_drawn_below_the_text_and_replaces_the_last_one(monkeypatch):
    ui, shown = P.BlockUI(False), []
    ui.clock(5)                                                # no window (dry run): nothing happens
    monkeypatch.setattr(ui.cv2, "imshow", lambda _name, img: shown.append(img.copy()))
    ui.enabled, ui._img = True, ui.draw("title", "1\n2\n3\n4", True)
    base = ui._img.copy()
    for left in (270, 9, 270):
        ui.clock(left)
    a, b, c = shown
    assert (a != base).any() and (a != b).any() and (a == c).all()
    assert (a[:440] == base[:440]).all() and (a[:, 700:] == base[:, 700:]).all()         # four lines and the footer stay
    assert P.mmss(270) == "4:30" and P.mmss(9.9) == "0:09"


# ---------------- the car is switched on after the checks ----------------
def wait(monkeypatch, listed, ui=None, name="WL_FPV_CAR_1", timeout=5.0, scan=lambda: None):
    monkeypatch.setattr(N, "SCAN_S", 0.1)
    monkeypatch.setattr(N, "WAIT_CAR_S", timeout)
    ui = ui or OneEnter(0)
    return N.wait_car(ui, name, 270.0, listed=listed, scan=scan), ui


def test_the_wait_goes_on_by_itself_when_the_car_is_in_range(monkeypatch):
    calls, answers = [], iter([["home"], ["home", "WL_FPV_CAR_2"]])                # then the car itself

    def listed():
        calls.append("list")
        return next(answers, ["home", "WL_FPV_CAR_1"])
    res, ui = wait(monkeypatch, listed, scan=lambda: calls.append("scan"))
    assert res == 0 and ui.titles == ["עכשיו להדליק את הרכב", "מתחברים לרכב"]
    assert calls[0] == "scan" and calls.count("list") == 3     # never the list from before a fresh scan


def test_any_car_will_do_when_none_was_named(monkeypatch):
    assert wait(monkeypatch, lambda: ["home", "WL_FPV_CAR_7"], name="WL_FPV_CAR_")[0] == 0


def test_no_car_or_the_stop_key_means_no_hop(monkeypatch):
    res, ui = wait(monkeypatch, lambda: ["home", "WL_FPV_CAR_2"], timeout=0.5)
    assert res == 1 and ui.titles[-1] == "הרכב לא נמצא"
    res, ui = wait(monkeypatch, lambda: ["WL_FPV_CAR_1"], FakeUI(lambda: True))    # the stop key wins over a car in range
    assert res == 1 and ui.titles[-1] == "נעצר"


def test_the_keys_work_while_windows_does_not_answer(monkeypatch):
    stuck = threading.Event()
    try:
        t0 = time.perf_counter()
        assert wait(monkeypatch, lambda: [], OneEnter(1), scan=stuck.wait)[0] == 0
        assert wait(monkeypatch, lambda: [], FakeUI(lambda: True), scan=stuck.wait)[0] == 1
        assert time.perf_counter() - t0 < 1.0
    finally:
        stuck.set()


def test_the_script_checks_first_then_asks_for_the_car_then_hops():
    ps1 = (Path(N.__file__).parent / "car_probe" / "newcar_block.ps1").read_text(encoding="ascii")
    code = "\n".join(line for line in ps1.splitlines() if not line.startswith("#"))
    steps = ["--sim @opts; exit", "if ($onCar)", "if ($busy", "--check @opts", "--wait-car $net @opts",
             "netsh wlan show networks", "netsh wlan add profile", "'car_hop.ps1'"]
    at = [code.index(s) for s in steps]
    assert at == sorted(at) and all(code.count(s) == 1 for s in steps)
    after = code[code.index("--wait-car"):].splitlines()[1]
    assert after.startswith("if ($LASTEXITCODE -ne 0)") and after.rstrip().endswith("exit 1 }")
