"""S14y6: the whole pink-board car block in one run (no web page, no keys to drive).

    .\\app\\tools\\car_probe\\pink_block.ps1            # the real car: WiFi hop, block, home WiFi again
    .\\app\\tools\\car_probe\\pink_block.ps1 -DryRun    # the same sequence on the sim car, WiFi untouched

Voice + a label window lead the operator, who only places the car:
 1. board: standing in a lane on the track (direction B), recorded 20 s;
 2. lap: from the same spot the car drives itself round the track for `--lap-s` s, with the race pipeline of
    `--profile`, speed capped at `--cap` % (`--lap-s 0` = no lap, e.g. a blank board);
 3. floor: turned by hand to face off the board, recorded 10 s;
 4. left / 5. right: the script drives full-lock circles at `--speed` % (S14q: 16 %) for `--drive-s` s.
The screen says in Hebrew what to do; nothing goes on until the operator presses Enter (no running clock), and
`--stages left,right` runs only some stages. Before a drive the board in the
picture must be still (hands off), else it asks again; a second Enter drives in any case: a stage is never lost to
the still test.
**Space / Esc = stop now, whatever window has the focus**: during the lap it ends only the lap (the block goes on
to the floor stage), anywhere else it ends the whole block. A drive also ends by
itself when the video stops for `VIDEO_LOST_S`. There is no board-edge detection: the operator watches the edge.

Each stage is a bundle (original.mp4, telemetry.csv, debug.csv) in races/s14y6/<time>/<stage>/; the detector runs
live only in the lap, the analysis is offline. The run log (stages, results, car stats) is <out> and block.json in that folder.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from app.telemetry.recorder import RaceRecorder
from app.training import yaw as Y
from app.training.sysid import UI, Abort

MAX_SPEED = 25.0                       # % : this is a measurement at crawl speed, never a fast drive
MAX_CAP = 33.0                         # % : the lap's highest speed cap (30 on the first drives; 33 = S14y14 speed trial, 2026-12-25)
VIDEO_LOST_S = 0.6                     # no new frame for this long while driving -> stop
STILL_S = 1.5                          # the picture must be still this long before the wheels turn
STILL_MAX = 0.5                        # motion of the lowest third of the picture (the board, not the people behind it):
                                       # block of 2026-12-13: standing <= 0.14, creeping 0.6, hand-held >= 3
WAIT_S = 240.0                         # no Enter for this long -> the stage is skipped
STAGES = ("board", "lap", "floor", "left", "right")
FONT = "C:/Windows/Fonts/arialbd.ttf"
VK_STOP, VK_ENTER = (0x20, 0x1B), 0x0D


def mmss(s: float) -> str:
    return f"{int(s) // 60}:{int(s) % 60:02d}"


class BlockUI(UI):
    """sysid's voice + window, and Space / Esc / Enter read system-wide: the stop must not need the focus."""

    def __init__(self, enabled: bool = True):
        super().__init__(enabled)
        self._key = None
        self._img: np.ndarray | None = None                    # the screen shown now; clock() draws on it
        if enabled and sys.platform == "win32":
            import ctypes
            self._key = ctypes.windll.user32.GetAsyncKeyState
            for vk in (*VK_STOP, VK_ENTER):
                self._key(vk)                                  # forget presses from before the start
        self.font = self.cv2.FontFace(FONT) if enabled and Path(FONT).is_file() else None

    def show(self, title: str, sub: str = "", speech: str | None = None, car: bool = False) -> None:
        """Hebrew title + lines, right-aligned. `car`: the car drives now (red), else the operator's turn (blue)."""
        print("===", title, "|", sub.replace("\n", " / "), flush=True)
        if not self.enabled:
            return
        if speech and self.voice and self.voice.poll() is None:
            try:
                self.voice.stdin.write(speech + "\n")
                self.voice.stdin.flush()
            except OSError:
                pass
        self._img = self.draw(title, sub, car)
        self.cv2.imshow("sysid", self._img)
        self.cv2.waitKey(1)

    def clock(self, left: float) -> None:
        """The time left of the drive, big, bottom left of the screen shown now. For the drive loop: digits only and no
        waitKey (the next poll_abort paints it), about 1 ms."""
        if not self.enabled or self._img is None:
            return
        cv2, img, h = self.cv2, self._img, self._img.shape[0]
        img[h - 170:h - 15, 20:470] = img[0, 0]
        cv2.putText(img, mmss(left), (30, h - 40), cv2.FONT_HERSHEY_SIMPLEX, 4.5, (255, 255, 255), 12)
        cv2.imshow("sysid", img)

    def beep(self, n: int = 3) -> None:
        """The drive is over. In a thread of its own: the loop that keeps the car stopped goes on."""
        if not self.enabled or sys.platform != "win32":
            return
        import winsound

        def play():
            for _ in range(n):
                try:
                    winsound.Beep(1500, 350)
                except RuntimeError:                           # no sound device
                    return
                time.sleep(0.15)
        threading.Thread(target=play, daemon=True).start()

    def draw(self, title: str, sub: str, car: bool) -> np.ndarray:
        cv2, w, h = self.cv2, 1400, 620
        img = np.full((h, w, 3), (30, 30, 150) if car else (90, 45, 10), np.uint8)
        rows = [(title, 64, 90, (255, 255, 255))]
        rows += [(t, 42, 180 + 64 * i, (170, 240, 255)) for i, t in enumerate(x for x in sub.split("\n") if x)]
        rows.append(("רווח = עצירה מיידית", 34, h - 30, (255, 255, 255)))
        for text, size, y, col in rows:
            if self.font is None:
                cv2.putText(img, text.encode("ascii", "replace").decode(), (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1, col, 2)
                continue
            probe = np.zeros((4, 4, 3), np.uint8)               # putText returns the pen's end x: the text width
            (x_end, _), _ = cv2.putText(probe, text, (0, 0), col, self.font, size)
            cv2.putText(img, text, (w - 40 - x_end, y), col, self.font, size)
        return img

    def _hit(self, vk: int) -> bool:
        return self._key is not None and bool(self._key(vk) & 0x8001)      # down now, or tapped since last asked

    def poll_abort(self) -> bool:
        window = super().poll_abort()                          # also keeps the window alive
        return any([self._hit(vk) for vk in VK_STOP]) or window

    def poll_enter(self) -> bool:
        return self._hit(VK_ENTER)


class Block:
    LAP_TEXT = ("להניח את הרכב בתוך נתיב, בכיוון הנסיעה, ולהתרחק.\n"
                "אין מה לעשות בזמן הנסיעה. ירד מהלוח?\nלהחזיר אותו לנתיב, או ללחוץ רווח לסיום ההקפה.")
    DRIVE_TEXT = "לא צריך לעשות כלום.\nרווח = סיום ההקפה."

    def __init__(self, car, ui, out_dir: Path, speed: float = 16.0, drive_s: float = 20.0,
                 pipe=None, cap: float = 20.0):
        if not 0 < speed <= MAX_SPEED:
            raise ValueError(f"speed must be in (0, {MAX_SPEED:.0f}] %")
        if not 0 < cap <= MAX_CAP:
            raise ValueError(f"cap must be in (0, {MAX_CAP:.0f}] %")
        self.car, self.ui, self.dir = car, ui, Path(out_dir)
        self.pipe, self.cap = pipe, float(cap)
        self.auto: str | None = None                           # lap only: "look" (pipeline runs, car stands) / "go"
        self.speed, self.drive_s = float(speed), float(drive_s)
        self.cmd = (50.0, 0.0)
        self.rec: RaceRecorder | None = None
        self.noise = 0.1
        self.stages: list[dict] = []
        self._prev: np.ndarray | None = None
        self.still_max = STILL_MAX
        self.low = 0.0                                         # motion score of the lowest third, last frame
        self.motion: float | None = None                       # last settle(): the median motion score
        self.lead = 0.0

    def _set(self, wheel: float, speed: float) -> None:
        self.cmd = (wheel, speed)
        self.car.set_control(*self.cmd)

    def _auto_step(self, img: np.ndarray, t: float) -> dict:
        """One race-pipeline step: its command goes out at once (capped); -> the debug.csv row."""
        from app.pipeline import debug_row
        take_reset = getattr(self.car, "take_reset", None)     # sim only: put back on the road after an exit
        if take_reset is not None and take_reset():
            self.pipe.reset()
        r = self.pipe.step(img, t)
        wheel, speed = float(r.cmd.wheel), float(r.cmd.speed)
        if not (math.isfinite(wheel) and math.isfinite(speed)):
            raise ValueError(f"non-finite command wheel={wheel} speed={speed}")
        self._set(wheel, min(speed, self.cap) if self.auto == "go" else 0.0)
        return debug_row(r)

    def pump(self, dur: float, on_frame=None) -> str:
        """Run `dur` s: resend the command every 50 ms (the car's dead man needs it), record the frames.
        -> "done", "early" (`on_frame(score)` was true) or "video_lost" (only while driving)."""
        end = time.perf_counter() + dur
        last = time.perf_counter()
        next_cmd = next_ui = 0.0
        while (now := time.perf_counter()) < end:
            if now >= next_ui:
                if self.ui.poll_abort():
                    self._set(50.0, 0.0)
                    raise Abort()
                next_ui = now + 0.05
            if self.cmd[1] > 0 and now - last > VIDEO_LOST_S:
                self._set(50.0, 0.0)
                return "video_lost"
            if now >= next_cmd:
                self.car.set_control(*self.cmd)
                next_cmd = now + 0.05
            if not self.car.wait_frame(0.03) or (f := self.car.get_frame()) is None:
                continue
            img, t, _ = f
            last = time.perf_counter()
            debug = self._auto_step(img, t) if self.auto else None
            if self.rec is not None:
                self.rec.write(self.rec.frames, t, *self.cmd, original=img, debug=debug)
            g = Y.gray_small(img)
            score = Y.motion_score(self._prev, g) if self._prev is not None else 0.0
            self.low = Y.motion_score(self._prev[2 * Y.H // 3:], g[2 * Y.H // 3:]) if self._prev is not None else 0.0
            self._prev = g
            if on_frame is not None and on_frame(score):
                return "early"
        return "done"

    def record(self, name: str, dur: float, wheel: float = 50.0, speed: float = 0.0, on_frame=None) -> str:
        size = self._size
        self.rec = RaceRecorder(self.dir / name, 25.0, size, write_overlay=False)
        res = "aborted"
        t0 = time.perf_counter()
        try:
            if speed > 0:
                self._set(wheel, 0.0)                          # the wheels reach the lock before the car moves
                self.pump(0.5)
            self._set(wheel, speed)
            res = self.pump(dur, on_frame)
            if speed > 0:
                self._set(50.0, 0.0)
                self.pump(1.0)
        finally:
            self._set(50.0, 0.0)
            rec, self.rec = self.rec, None
            rec.close({"stage": name, "result": res})
            self.stages.append({"stage": name, "result": res, "frames": rec.frames, "wheel": wheel, "speed": speed,
                                "motion": self.motion,
                                "seconds": round(time.perf_counter() - t0, 1)})
        return res

    def _countdown(self, dur: float):
        """pump() hook of a drive of `dur` s: puts the whole seconds left on the screen when they change. pump() calls it after
        the command went out and the frame was recorded: drawing never delays that frame's command."""
        show, end, last = getattr(self.ui, "clock", None), time.perf_counter() + dur, None

        def tick(_score) -> None:
            nonlocal last
            left = max(0, math.ceil(end - time.perf_counter()))
            if show is not None and left != last:
                last = left
                show(left)
        return tick

    def _sound(self) -> None:
        beep = getattr(self.ui, "beep", None)
        if beep is not None:
            beep()

    def lap(self, dur, name: str = "lap") -> str:
        """The car drives itself from where it stands for `dur` s (or `dur()` s, asked when it starts to drive). The operator
        sees the length before Enter and the time left during the drive, and hears its end unless a stop key ended it. Never
        raises for a stop key or a pipeline error: the car is stopped, the bundle closed and the block goes on."""
        ask = dur if callable(dur) else lambda: dur
        if not self.ready(name, f"הרכב ייסע לבד, עד {mmss(ask())} דקות", self.LAP_TEXT, "Lap. Put the car in its lane.",
                          self.lead):
            return "skipped"
        dur = ask()
        self.ui.show("הרכב נוסע לבד על המסלול", f"{self.DRIVE_TEXT}\nהנסיעה תיגמר לבד, עם צליל.\nהשעון למטה: הזמן שנשאר.",
                     car=True)
        self.pipe.reset()
        extra = tuple(self.pipe.debug_fields())
        self.rec = RaceRecorder(self.dir / name, 25.0, self._size, write_overlay=False, debug_extra=extra)
        res, t0, clock = "error", time.perf_counter(), time.strftime("%H:%M:%S")
        try:
            self.auto = "look"                                 # paper colour / polarity start-up, standing
            self.pump(1.0)
            self.auto = "go"
            res = self.pump(dur, self._countdown(dur))
            self.auto = None
            self._set(50.0, 0.0)
            self._sound()
            self.pump(1.0)
        except Abort:
            res = "stopped_by_key"
        except Exception as e:  # noqa: BLE001  any pipeline fault: stop the car, keep the recording
            res = f"error: {type(e).__name__}: {e}"
            self._set(50.0, 0.0)
            self._sound()
        finally:
            self.auto = None
            self._set(50.0, 0.0)
            rec, self.rec = self.rec, None
            rec.close({"stage": name, "result": res, "cap": self.cap})
            self.stages.append({"stage": name, "result": res, "frames": rec.frames, "cap": self.cap, "clock": clock,
                                "seconds": round(time.perf_counter() - t0, 1)})
        self.ui.show("הנסיעה נגמרה", "אפשר לגשת לרכב.", "Lap over.")
        end = time.perf_counter() + 1.0
        while time.perf_counter() < end:                       # the same key press must not also end the block
            self._set(50.0, 0.0)
            self.ui.poll_abort()
            time.sleep(0.05)
        return res

    def wait(self, title: str, what: str, speech: str, lead: float) -> bool:
        """Tell the operator what to do and wait for Enter. False = no Enter for `WAIT_S`. A dry run without a
        window cannot press Enter: it goes on after `lead` s."""
        self._set(50.0, 0.0)
        manual = getattr(self.ui, "enabled", True)
        self.ui.show(title, what + "\nכשמוכן: ללחוץ Enter", speech)
        self.ui.poll_enter()
        end = time.perf_counter() + (WAIT_S if manual else lead)
        while time.perf_counter() < end:
            self.pump(0.1)
            if self.ui.poll_enter():
                return True
        return not manual

    def settle(self, timeout: float = 8.0) -> bool:
        """True once the board in front of the car stands still (median of the last `STILL_S`)."""
        win: deque = deque(maxlen=max(5, round(25 * STILL_S)))

        def still(_score):
            win.append(self.low)
            return len(win) == win.maxlen and float(np.median(win)) < self.still_max
        ok = self.pump(timeout, still) == "early"
        self.motion = round(float(np.median(win)), 2) if win else None
        return ok

    def ready(self, name: str, title: str, what: str, speech: str, lead: float) -> bool:
        """Enter, then a still board -> True. If it still seems to move, ask once more: that second Enter is the
        operator's word and drives after 3 s whatever the picture says. False = no Enter (stage skipped)."""
        if self.wait(title, what, speech, lead):
            self.ui.show("ידיים הצידה, הרכב מתחיל לנסוע", "", "Hands off.", car=True)
            if self.settle():
                return True
            if self.wait("נראה שהרכב עוד זז", "אם הוא עומד במקום והידיים רחוקות: ללחוץ Enter,\nוהוא ייסע בכל מקרה.",
                         "Is the car still? Press enter.", lead):
                self.ui.show("ידיים הצידה, הרכב נוסע בעוד 3 שניות", "", "Hands off.", car=True)
                self.pump(3.0)
                return True
        self.ui.show("השלב דולג", "לא נלחץ Enter", "Skipped.")
        self.stages.append({"stage": name, "result": "skipped", "frames": 0, "motion": self.motion})
        return False

    def drive(self, name: str, wheel: float, title: str, what: str, speech: str, lead: float) -> None:
        if not self.ready(name, title, what, speech, lead):
            return
        self.ui.show("הרכב נוסע במעגל לבד", f"במשך {self.drive_s:.0f} שניות. רק לשמור שלא ייפול מהלוח.", car=True)
        res = self.record(name, self.drive_s, wheel, self.speed)
        self.ui.show("הרכב נעצר", "הווידאו נקטע" if res == "video_lost" else "", "Stopped.")
        self.pump(1.5)

    def connect(self) -> None:
        """Wait up to 12 s for the first frame (wheels neutral); sets the recording size. RuntimeError: no video."""
        self.ui.show("מתחבר לרכב", "מחכה לתמונה מהמצלמה", "Starting.")
        end = time.perf_counter() + 12
        f = None
        while f is None and time.perf_counter() < end:
            self.car.set_control(50.0, 0.0)
            if self.ui.poll_abort():
                raise Abort()
            f = self.car.get_frame() if self.car.wait_frame(0.1) else None
        if f is None:
            raise RuntimeError("no video from the car within 12 s: nothing was driven")
        self._size = (f[0].shape[1], f[0].shape[0])

    def run(self, still_s: float = 20.0, floor_s: float = 10.0, lead: float = 25.0, lap_s: float = 60.0,
            stages: tuple[str, ...] = STAGES) -> dict:
        t0 = time.perf_counter()
        self.lead = lead
        meta = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "speed": self.speed, "drive_s": self.drive_s,
                "cap": self.cap, "lap_s": lap_s if self.pipe is not None else 0.0,
                "aborted": False, "error": None}
        try:
            self.connect()
            if "board" in stages and self.wait(
                    "צילום המסלול בעמידה", "להניח את הרכב בתוך נתיב, בכיוון הנסיעה.\nהוא יעמוד ויצלם. לא לגעת בו.",
                    "Board. Put the car in its lane.", lead):
                self.ui.show("מצלם", f"במשך {still_s:.0f} שניות. לא לגעת ברכב.", "Recording.")
                scores: list[float] = []
                self.record("board", still_s, on_frame=lambda s: scores.append(s))
                self.noise = float(np.median(scores)) if scores else 0.1
            if "lap" in stages and self.pipe is not None and lap_s > 0:
                self.lap(lap_s)
            if "floor" in stages and self.wait(
                    "צילום הרצפה בעמידה", "להניח את הרכב על קצה הלוח, והמצלמה פונה החוצה לרצפה.\n"
                    "הוא לא ייסע, רק יצלם. לא לגעת בו.", "Floor. Face the car to the floor.", lead):
                self.ui.show("מצלם", f"במשך {floor_s:.0f} שניות. לא לגעת ברכב.", "Recording.")
                self.record("floor", floor_s)
            film = "פונה לאורך הלוח. הקווים לא חשובים.\nהטלפון מצלם וידאו מלמעלה, כל הלוח בתמונה."
            if "left" in stages:
                self.drive("left", 0.0, "מעגלים שמאלה", "להניח את הרכב 15 ס\"מ מימין לאמצע הלוח,\n" + film,
                           "Left circles.", lead)
            if "right" in stages:
                self.drive("right", 100.0, "מעגלים ימינה", "להניח את הרכב 15 ס\"מ משמאל לאמצע הלוח,\n" + film,
                           "Right circles.", lead)
            self.ui.show("סיימנו. תודה!", "אפשר לכבות את הרכב.", "Done.")
            self.pump(2.0)
        except Abort:
            meta["aborted"] = True
            self.ui.show("נעצר", "נלחץ מקש העצירה", "Stopped.")
        except RuntimeError as e:
            meta["error"] = str(e)
            self.ui.show("אין תמונה מהרכב", "לא הייתה נסיעה. לבדוק שהרכב דלוק.", "Failed. No video.")
        finally:
            self.car.set_control(50.0, 0.0)
        meta.update(seconds=round(time.perf_counter() - t0, 1), noise=round(self.noise, 3), stages=self.stages)
        return meta


class SimLive:
    """The sim car in real time behind the calls the block uses (`--sim`: dry run of the sequence only)."""

    def __init__(self, track: str = "x_home", fps: float = 25.0):
        from app.sim import track_gen
        from app.sim.sim_car import SimCar
        from app.sim.vehicle import CarParams, car_yaml_path
        p = CarParams.from_yaml(car_yaml_path("real_board"))
        self.sim = SimCar(track_gen.get_track(track, lane_w=p.lane_w_m), p, fps=fps, proc_s=0.012, duration_s=3600.0)
        self.period, self._next = 1.0 / fps, time.perf_counter()

    def wait_frame(self, timeout: float = 0.1) -> bool:
        left = self._next - time.perf_counter()
        time.sleep(max(0.0, min(left, timeout)))
        return left <= timeout

    def get_frame(self):
        now = time.perf_counter()
        if now < self._next:
            return None
        self._next = max(self._next + self.period, now)
        f = self.sim.get_frame()
        return None if f is None else (f[0], now, f[2])

    def set_control(self, wheel: float, speed: float) -> None:
        self.sim.set_control(wheel, speed)

    def take_reset(self) -> bool:
        return self.sim.take_reset()

    def stats(self) -> dict:
        return {"sim": True, "sim_exits": self.sim.ref.exits, "sim_laps": self.sim.ref.laps}

    def stop(self) -> None:
        self.sim.stop()


def make_pipe(profile: str | None):
    """(the race pipeline, profile name) as the web app builds it; None = race_default."""
    from app.control.profiles import load_profiles
    from app.pipeline import Pipeline
    from app.web.server import controller_cfgs
    profiles, default = load_profiles()
    name = profile or default
    if name not in profiles:
        raise SystemExit(f"unknown profile {name!r}; known: {', '.join(sorted(profiles))}")
    return Pipeline(controller="pd", **controller_cfgs(profiles[name].config, "pd")), name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("car_ip", nargs="?", help="car IP (car_hop passes the gateway)")
    ap.add_argument("out", nargs="?", type=Path, help="run log JSON")
    ap.add_argument("--sim", action="store_true", help="dry run on the sim car")
    ap.add_argument("--speed", type=float, default=16.0)
    ap.add_argument("--drive-s", type=float, default=20.0)
    ap.add_argument("--lap-s", type=float, default=60.0, help="seconds of self-driving on the track; 0 = none")
    ap.add_argument("--cap", type=float, default=20.0, help="speed cap of the lap, %%")
    ap.add_argument("--profile", help="config profile of the lap (default: race_default)")
    ap.add_argument("--stages", default=",".join(STAGES), help="comma list of stages to run, e.g. left,right")
    ap.add_argument("--check", action="store_true", help="only build the pipeline and exit (before the WiFi hop)")
    ap.add_argument("--lead", type=float, default=25.0, help="--no-ui only: seconds to wait instead of Enter")
    ap.add_argument("--no-ui", action="store_true", help="no window and no voice (dry run only)")
    a = ap.parse_args(argv)
    stages = tuple(x.strip() for x in a.stages.split(",") if x.strip())
    if not stages or set(stages) - set(STAGES):
        ap.error(f"--stages must be from {','.join(STAGES)}")
    if a.check:
        print("profile ok:", make_pipe(a.profile)[1])
        return 0
    if not a.sim and not a.car_ip:
        ap.error("car_ip is required without --sim")
    if a.no_ui and not a.sim:
        ap.error("--no-ui leaves no stop key: only with --sim")
    if not 0 < a.speed <= MAX_SPEED:
        ap.error(f"--speed must be in (0, {MAX_SPEED:.0f}]")
    if not 0 < a.cap <= MAX_CAP:
        ap.error(f"--cap must be in (0, {MAX_CAP:.0f}]")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")      # Hebrew titles in car_hop's redirected log
    pipe, profile = make_pipe(a.profile) if a.lap_s > 0 and "lap" in stages else (None, None)
    if a.sim:
        car = SimLive()
    else:
        from app.real.config import RealCarConfig
        from app.real.real_car import RealCar
        car = RealCar(RealCarConfig.from_yaml(car_ip=a.car_ip))
    out_dir = Path("races/s14y6") / time.strftime("sim_%Y%m%d_%H%M%S" if a.sim else "%Y%m%d_%H%M%S")
    ui = None
    try:
        ui = BlockUI(not a.no_ui)
        block = Block(car, ui, out_dir, a.speed, a.drive_s, pipe, a.cap)
        if a.sim:
            block.still_max = 8.0                              # the sim's frame noise alone reads ~4
        meta = block.run(lead=a.lead, lap_s=a.lap_s, stages=stages)
        meta["profile"] = profile
        meta["stats"] = car.stats()
    finally:
        car.stop()                                             # neutral burst, also after a crash
        if ui is not None:
            ui.close()
    out_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(meta, indent=1)
    for p in filter(None, (out_dir / "block.json", a.out)):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    print(text, f"\nbundles: {out_dir}", flush=True)
    return 1 if meta["error"] or meta["aborted"] else 0


if __name__ == "__main__":
    sys.exit(main())
