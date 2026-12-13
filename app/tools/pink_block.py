"""S14y6: the whole pink-board car block in one run (no web page, no keys to drive).

    .\\app\\tools\\car_probe\\pink_block.ps1            # the real car: WiFi hop, block, home WiFi again
    .\\app\\tools\\car_probe\\pink_block.ps1 -DryRun    # the same sequence on the sim car, WiFi untouched

Voice + a label window lead the operator, who only places the car:
 1. board: standing in a lane on the track (direction B), recorded 20 s;
 2. lap: from the same spot the car drives itself round the track for `--lap-s` s, with the race pipeline of
    `--profile`, speed capped at `--cap` % (`--lap-s 0` = no lap, e.g. a blank board);
 3. floor: turned by hand to face off the board, recorded 10 s;
 4. left / 5. right: the script drives full-lock circles at `--speed` % (S14q: 16 %) for `--drive-s` s.
Before a drive it waits until the picture is still (hands off); a car that never settles is not driven.
**Space / Esc = stop now, whatever window has the focus**: during the lap it ends only the lap (the block goes on
to the floor stage), anywhere else it ends the whole block. Enter = skip the rest of a wait. A drive also ends by
itself when the video stops for `VIDEO_LOST_S`. There is no board-edge detection: the operator watches the edge.

Each stage is a bundle (original.mp4, telemetry.csv, debug.csv) in races/s14y6/<time>/<stage>/; the detector runs
live only in the lap, the analysis is offline. The run log (stages, results, car stats) is <out> and block.json in that folder.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np

from app.telemetry.recorder import RaceRecorder
from app.training import yaw as Y
from app.training.sysid import UI, Abort, onset_limit

MAX_SPEED = 25.0                       # % : this is a measurement at crawl speed, never a fast drive
MAX_CAP = 30.0                         # % : the lap's highest speed cap (first drives on this board)
VIDEO_LOST_S = 0.6                     # no new frame for this long while driving -> stop
STILL_S = 1.5                          # the picture must be still this long before the wheels turn
VK_STOP, VK_ENTER = (0x20, 0x1B), 0x0D


class BlockUI(UI):
    """sysid's voice + window, and Space / Esc / Enter read system-wide: the stop must not need the focus."""

    def __init__(self, enabled: bool = True):
        super().__init__(enabled)
        self._key = None
        if enabled and sys.platform == "win32":
            import ctypes
            self._key = ctypes.windll.user32.GetAsyncKeyState
            for vk in (*VK_STOP, VK_ENTER):
                self._key(vk)                                  # forget presses from before the start

    def _hit(self, vk: int) -> bool:
        return self._key is not None and bool(self._key(vk) & 0x8001)      # down now, or tapped since last asked

    def poll_abort(self) -> bool:
        window = super().poll_abort()                          # also keeps the window alive
        return any([self._hit(vk) for vk in VK_STOP]) or window

    def poll_enter(self) -> bool:
        return self._hit(VK_ENTER)


class Block:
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
                                "seconds": round(time.perf_counter() - t0, 1)})
        return res

    def lap(self, dur: float) -> str:
        """The car drives itself from where it stands. Never raises for a stop key or a pipeline error: the car is
        stopped, the bundle closed and the block goes on."""
        self.ui.show("Lap", "hands off - driving starts", "Hands off. The car drives by itself.")
        if not self.settle():
            self.stages.append({"stage": "lap", "result": "skipped_not_still", "frames": 0})
            self.ui.show("Skipped", "the car never stood still", "The car is not still. Lap skipped.")
            return "skipped_not_still"
        self.ui.show("Lap", f"cap {self.cap:.0f} %, {dur:.0f} s - SPACE ends the lap")
        self.pipe.reset()
        extra = tuple(self.pipe.debug_fields())
        self.rec = RaceRecorder(self.dir / "lap", 25.0, self._size, write_overlay=False, debug_extra=extra)
        res, t0 = "error", time.perf_counter()
        try:
            self.auto = "look"                                 # paper colour / polarity start-up, standing
            self.pump(1.0)
            self.auto = "go"
            res = self.pump(dur)
            self.auto = None
            self._set(50.0, 0.0)
            self.pump(1.0)
        except Abort:
            res = "stopped_by_key"
        except Exception as e:  # noqa: BLE001  any pipeline fault: stop the car, keep the recording
            res = f"error: {type(e).__name__}: {e}"
        finally:
            self.auto = None
            self._set(50.0, 0.0)
            rec, self.rec = self.rec, None
            rec.close({"stage": "lap", "result": res, "cap": self.cap})
            self.stages.append({"stage": "lap", "result": res, "frames": rec.frames, "cap": self.cap,
                                "seconds": round(time.perf_counter() - t0, 1)})
        self.ui.show("Lap over", res[:60], "Lap over.")
        end = time.perf_counter() + 1.0
        while time.perf_counter() < end:                       # the same key press must not also end the block
            self._set(50.0, 0.0)
            self.ui.poll_abort()
            time.sleep(0.05)
        return res

    def wait(self, title: str, what: str, speech: str, lead: float) -> None:
        """Give the operator `lead` s (Enter = go now) with a countdown in the window."""
        self._set(50.0, 0.0)
        self.ui.show(title, what, speech)
        self.ui.poll_enter()
        end = time.perf_counter() + lead
        while (left := end - time.perf_counter()) > 0:
            self.ui.show(title, f"{what}   {left:.0f} s  (ENTER = now)")
            self.pump(min(1.0, left))
            if self.ui.poll_enter():
                return

    def settle(self, timeout: float = 20.0) -> bool:
        """True once the median frame difference of the last `STILL_S` is at the still level of stage 1."""
        win: deque = deque(maxlen=max(5, round(25 * STILL_S)))
        lim = onset_limit(self.noise)

        def still(score):
            win.append(score)
            return len(win) == win.maxlen and float(np.median(win)) < lim
        return self.pump(timeout, still) == "early"

    def drive(self, name: str, wheel: float, title: str, what: str, speech: str, lead: float) -> None:
        self.wait(title, what, speech, lead)
        self.ui.show("Hands off", "waiting for a still picture", "Hands off. Driving starts.")
        if not self.settle():
            self.ui.show("Skipped", "the car never stood still", "The car is not still. Drive skipped.")
            self.stages.append({"stage": name, "result": "skipped_not_still", "frames": 0})
            self.pump(2.0)
            return
        self.ui.show(title, f"{self.speed:.0f} %, {self.drive_s:.0f} s - watch the board edge")
        res = self.record(name, self.drive_s, wheel, self.speed)
        self.ui.show("Stopped", res, "Video lost. Car stopped." if res == "video_lost" else "Stopped.")
        self.pump(1.5)

    def run(self, still_s: float = 20.0, floor_s: float = 10.0, lead: float = 25.0, lap_s: float = 60.0) -> dict:
        t0 = time.perf_counter()
        meta = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "speed": self.speed, "drive_s": self.drive_s,
                "cap": self.cap, "lap_s": lap_s if self.pipe is not None else 0.0,
                "aborted": False, "error": None}
        try:
            self.ui.show("Starting", "waiting for video", "Starting. Waiting for video.")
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
            self.wait("Board", "car on the board, hands off", "Leave the car still in its lane.", min(5.0, lead))
            scores: list[float] = []
            self.record("board", still_s, on_frame=lambda s: scores.append(s))
            self.noise = float(np.median(scores)) if scores else 0.1
            if self.pipe is not None and lap_s > 0:
                self.lap(lap_s)
            self.wait("Floor", "turn the car to face the floor", "Turn the car to face the floor, then let go.",
                      0.6 * lead)
            self.ui.show("Floor", "recording, keep it still", "Recording.")
            self.record("floor", floor_s)
            self.drive("left", 0.0, "Left circles", "car right of the middle, start the phone video",
                       "Left circles next. Put the car right of the middle, and start the phone video.", lead)
            self.drive("right", 100.0, "Right circles", "car left of the middle",
                       "Right circles next. Put the car left of the middle.", lead)
            self.ui.show("Done", "switch the car off", "Done. Switch the car off.")
        except Abort:
            meta["aborted"] = True
            self.ui.show("STOPPED", "stopped by key", "Stopped.")
        except RuntimeError as e:
            meta["error"] = str(e)
            self.ui.show("FAILED", str(e)[:60], "Failed. No video.")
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
    ap.add_argument("--check", action="store_true", help="only build the pipeline and exit (before the WiFi hop)")
    ap.add_argument("--lead", type=float, default=25.0, help="seconds to place the car before a drive")
    ap.add_argument("--no-ui", action="store_true", help="no window and no voice (dry run only)")
    a = ap.parse_args(argv)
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
    pipe, profile = make_pipe(a.profile) if a.lap_s > 0 else (None, None)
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
        meta = Block(car, ui, out_dir, a.speed, a.drive_s, pipe, a.cap).run(lead=a.lead, lap_s=a.lap_s)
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
