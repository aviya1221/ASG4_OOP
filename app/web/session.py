"""Live drive session behind the web app (S11): one car, one control thread, safety latches.

Threads
- **control** (`_control_loop`): car.get_frame() -> command -> car.set_control(). The command
  is the joystick (mode "manual"), the pipeline (mode "race", 60 s) or 0% speed ("idle",
  "killed"). Nothing slow runs here: the overlay, JPEG and the recorder run on
- **output** (`_output_loop`): draws the overlay, writes the race bundle (RaceRecorder) and
  encodes the newest JPEG for the MJPEG stream (S5: encoding in the control thread raised
  p95 from 15 to 20 ms).
- **watchdog** (`_watchdog_loop`, every 50 ms):
  - REQ-05 frame watchdog: no new frame for `frame_timeout_s` (500 ms) -> speed 0%.
  - client watchdog: while driving, no message from the phone for `client_timeout_s`
    -> kill (the kill path is phone -> laptop -> car, so a dropped phone must stop the car).

Kill (NFR-05: speed 0% within 200 ms): `kill()` sends speed 0 to the car from the caller's
thread at once (it does not wait for the next frame), latches the "killed" mode, stops a
running race and closes the bundle. Only `arm()` leaves "killed". `last_kill_ms` is the time
from the kill request to the car having the 0% command.

Car access is serialised by one lock, because SimCar is not thread-safe (set_control from the
kill thread would race the vehicle step in get_frame).
"""
from __future__ import annotations

import queue
import threading
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from app.car_interface import CarInterface
from app.pipeline import Pipeline, StepResult, debug_row
from app.telemetry.overlay import draw_overlay
from app.telemetry.recorder import RaceRecorder

MODES = ("idle", "manual", "race", "killed")


@dataclass
class SessionConfig:
    race_s: float = 60.0
    frame_timeout_s: float = 0.5        # REQ-05
    client_timeout_s: float = 1.0       # phone silent this long while driving -> kill
    joy_timeout_s: float = 0.5          # manual: joystick older than this -> speed 0 (dead man)
    require_client: bool = True         # client watchdog on (off for scripted / laptop-only use)
    realtime: bool = True               # pace a virtual-clock car (SimCar) to the wall clock
    races_dir: Path = Path("races")
    jpeg_quality: int = 70
    stream_width: int = 640             # MJPEG frames are downscaled to this width
    fps_hint: float = 25.0              # recorder fps for sources without a nominal rate


@dataclass
class _Out:
    """One processed frame for the output thread."""
    frame: np.ndarray
    t: float
    idx: int
    wheel: float
    speed: float
    mode: str
    r: StepResult | None
    rec: RaceRecorder | None
    rec_idx: int
    rec_t: float


@dataclass
class Status:
    mode: str = "idle"
    t: float = 0.0
    frame: int = -1
    wheel: float = 50.0
    speed: float = 0.0
    race_left_s: float | None = None
    lap_counting: bool = False          # REQ-69: the source counts laps (sim); False -> page shows N/A
    laps: int | None = None             # loops completed in the current / last race
    recording: str | None = None
    watchdog: bool = False
    last_kill_ms: float | None = None
    kill_reason: str | None = None
    fps: float = 0.0
    proc_ms: float = 0.0
    message: str = ""
    extra: dict = field(default_factory=dict)


class DriveSession:
    def __init__(self, car: CarInterface, pipe: Pipeline, cfg: SessionConfig | None = None,
                 make_car: Callable[[], CarInterface] | None = None,
                 truth: Callable[[], dict] | None = None,
                 lap_count: Callable[[], int] | None = None):
        """`make_car`: builds a fresh car when the source runs out (video end); `truth`: extra
        status values (the sim's ground truth); `lap_count`: total loops the source has counted
        (the sim's Referee), None when it cannot count laps (recorded video, real car)."""
        self.car, self.pipe = car, pipe
        self.cfg = cfg or SessionConfig()
        self.make_car, self.truth, self.lap_count = make_car, truth, lap_count
        self._lap0 = 0
        self._car_lock = threading.Lock()
        self._lock = threading.RLock()
        self.status = Status(lap_counting=lap_count is not None)
        self._joy = (50.0, 0.0)
        self._joy_wall = 0.0
        self._client_wall = time.perf_counter()
        self._last_frame_wall = time.perf_counter()
        self._race_t0: float | None = None
        self._rec: RaceRecorder | None = None
        self._rec_idx = 0
        self._rec_t0: float | None = None
        self._rec_meta: dict = {}
        self._pending_rec: Path | None = None
        self._out_q: queue.Queue[_Out | None] = queue.Queue(maxsize=512)
        self._jpeg: bytes | None = None
        self._jpeg_cond = threading.Condition()
        self._jpeg_seq = 0
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._ms: list[float] = []

    # ---------------- lifecycle ----------------
    def start(self) -> "DriveSession":
        for name, fn in (("control", self._control_loop), ("output", self._output_loop),
                         ("watchdog", self._watchdog_loop)):
            th = threading.Thread(target=fn, name=f"drive-{name}", daemon=True)
            th.start()
            self._threads.append(th)
        return self

    def close(self) -> None:
        self.kill("shutdown")
        self._stop.set()
        self._out_q.put(None)
        for th in self._threads:
            th.join(timeout=2.0)
        with self._car_lock:
            self.car.stop()

    # ---------------- commands (any thread) ----------------
    def heartbeat(self) -> None:
        self._client_wall = time.perf_counter()

    def joystick(self, wheel: float, speed: float) -> None:
        self.heartbeat()
        self._joy = (float(np.clip(wheel, 0, 100)), float(np.clip(speed, 0, 100)))
        self._joy_wall = time.perf_counter()

    def manual(self) -> bool:
        with self._lock:
            if self.status.mode == "killed":
                return False
            self._end_race()
            self._joy, self._joy_wall = (50.0, 0.0), 0.0
            self.status.mode = "manual"
            self.heartbeat()
            return True

    def start_race(self) -> bool:
        """Autonomous 60 s race; always records a bundle."""
        with self._lock:
            if self.status.mode == "killed":
                return False
            self._end_race()
            with self._car_lock:
                self.pipe.reset()
            self.start_recording(prefix="race")
            self._race_t0 = None                  # set on the next frame (capture time)
            self.status.mode = "race"
            self.heartbeat()
            return True

    def idle(self) -> None:
        with self._lock:
            if self.status.mode != "killed":
                self._end_race()
                self.status.mode = "idle"
        self._send(self.status.wheel, 0.0)

    def kill(self, reason: str = "button") -> float:
        """Speed 0% now, latched until arm(). Returns ms from request to command sent."""
        w0 = time.perf_counter()
        self._send(50.0, 0.0)
        ms = (time.perf_counter() - w0) * 1e3
        with self._lock:
            self.status.mode = "killed"
            self.status.last_kill_ms = round(ms, 2)
            self.status.kill_reason = reason
            self._race_t0 = None
            self.stop_recording()
        return ms

    def arm(self) -> None:
        with self._lock:
            if self.status.mode == "killed":
                self.status.mode = "idle"
                self.status.kill_reason = None
            self.heartbeat()

    def start_recording(self, prefix: str = "manual") -> str | None:
        with self._lock:
            if self._rec is not None:
                return self.status.recording
            name = time.strftime(f"web_{prefix}_%Y%m%d_%H%M%S")
            self._rec_meta = {"mode": f"web_{prefix}", "source": type(self.car).__name__,
                              "controller": "manual" if prefix == "manual" else "pipeline"}
            self._pending_rec = self.cfg.races_dir / name
            self.status.recording = name
            return name

    def stop_recording(self) -> None:
        with self._lock:
            self._pending_rec = None
            rec, self._rec = self._rec, None
            self.status.recording = None
        if rec is not None:
            self._out_q.put(_Out(None, 0, 0, 0, 0, "", None, rec, -1, 0))  # close marker, in order

    def _end_race(self) -> None:
        if self.status.mode == "race":
            self._race_t0 = None
            self.stop_recording()

    def _send(self, wheel: float, speed: float) -> None:
        with self._car_lock:
            self.car.set_control(wheel, speed)
        self.status.wheel, self.status.speed = float(wheel), float(speed)

    # ---------------- MJPEG ----------------
    def wait_jpeg(self, last_seq: int, timeout: float = 1.0) -> tuple[int, bytes | None]:
        with self._jpeg_cond:
            self._jpeg_cond.wait_for(lambda: self._jpeg_seq != last_seq or self._stop.is_set(), timeout)
            return self._jpeg_seq, self._jpeg

    def snapshot(self) -> dict:
        s = self.status
        d = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.__dict__.items() if k != "extra"}
        d.update(s.extra)
        return d

    # ---------------- threads ----------------
    def _get_frame(self):
        with self._car_lock:
            f = self.car.get_frame()
        if f is None and self.make_car is not None and not self._stop.is_set():
            with self._car_lock:
                self.car.stop()
                self.car = self.make_car()
                self.pipe.reset()
                f = self.car.get_frame()
            self._wall0 = None
        return f

    def _control_loop(self) -> None:
        self._wall0: float | None = None
        t_first = 0.0
        while not self._stop.is_set():
            f = self._get_frame()
            if f is None:
                time.sleep(0.05)
                continue
            frame, t, idx = f
            if self.cfg.realtime:                       # virtual clock -> wall clock
                if self._wall0 is None:
                    self._wall0, t_first = time.perf_counter(), t
                wait = (t - t_first) - (time.perf_counter() - self._wall0)
                if wait > 0:
                    time.sleep(wait)
                elif wait < -0.5:                       # fell behind: re-anchor, do not burst
                    self._wall0, t_first = time.perf_counter(), t
            self._last_frame_wall = time.perf_counter()
            take_reset = getattr(self.car, "take_reset", None)
            if take_reset is not None and take_reset():
                self.pipe.reset()
            w0 = time.perf_counter()
            with self._lock:
                mode = self.status.mode
                if mode == "race" and self._race_t0 is None:
                    self._race_t0 = t
                    self._lap0 = self._laps_total() or 0
            r = None
            if mode == "race":
                r = self.pipe.step(frame, t)
                wheel, speed = r.cmd.wheel, r.cmd.speed
            elif mode == "manual":
                fresh = time.perf_counter() - self._joy_wall <= self.cfg.joy_timeout_s
                wheel, speed = self._joy if fresh else (self._joy[0], 0.0)
            else:
                wheel, speed = 50.0, 0.0
            with self._lock:                            # a kill may have landed meanwhile
                if self.status.mode != mode:
                    wheel, speed = 50.0, 0.0
                    mode = self.status.mode
                self._send(wheel, speed)
                self._ms.append((time.perf_counter() - w0) * 1e3)
                st = self.status
                st.t, st.frame, st.watchdog = t, idx, False
                if mode == "race" and self._race_t0 is not None:
                    st.race_left_s = max(0.0, self.cfg.race_s - (t - self._race_t0))
                    st.laps = self._race_laps()
                else:
                    st.race_left_s = None
                if self.truth is not None:
                    st.extra = self.truth()
                rec, rec_idx, rec_t = self._recorder_for(frame, t)
            self._enqueue(_Out(frame, t, idx, wheel, speed, mode, r, rec, rec_idx, rec_t))
            if mode == "race" and st.race_left_s == 0.0:
                with self._lock:
                    st.message = f"race finished: {st.recording}"
                    self._end_race()
                    st.mode = "idle"
                self._send(50.0, 0.0)

    def _laps_total(self) -> int | None:
        return None if self.lap_count is None else int(self.lap_count())

    def _race_laps(self) -> int | None:
        """REQ-69: loops completed since the race started; None without lap counting. The
        last race's count stays shown after it ends, until the next race starts."""
        n = self._laps_total()
        if n is None:
            return None
        if n < self._lap0:                     # source restarted (new SimCar): count from 0
            self._lap0 = 0
        return n - self._lap0

    def _recorder_for(self, frame: np.ndarray, t: float):
        """Opens a pending recorder on its first frame (it needs the size); returns
        (recorder, frame index in the bundle, time) or (None, ...)."""
        pending = self._pending_rec
        if pending is not None and self._rec is None:
            h, w = frame.shape[:2]
            fps = getattr(self.car, "fps", None) or self.cfg.fps_hint
            self._rec = RaceRecorder(pending, fps, (w, h))
            self._rec_idx = 0
            self._pending_rec = None
        if self._rec is None:
            return None, 0, 0.0
        i = self._rec_idx
        self._rec_idx += 1
        return self._rec, i, t

    def _enqueue(self, item: _Out) -> None:
        try:
            self._out_q.put_nowait(item)
        except queue.Full:                    # never block the control thread
            if item.rec is None:
                return
            self._out_q.put(item, timeout=0.2)

    def _output_loop(self) -> None:
        dc = self.pipe.det_cfg
        y_top = dc.scan_top * dc.proc_h
        last_jpeg = 0.0
        while True:
            item = self._out_q.get()
            if item is None:
                break
            if item.rec_idx < 0:                       # close marker
                self._close_rec(item.rec)
                continue
            r = item.r
            ms = {"det": r.ms["det"], "all": r.ms["total"]} if r is not None else None
            lines = [f"{item.mode.upper()}  wheel {item.wheel:.0f}%  speed {item.speed:.0f}%"]
            info = {"lines": lines}
            if r is not None:
                info.update(det=r.det, active=r.active, trust=r.trust, sanity=r.sanity)
            ovl = draw_overlay(item.frame, r.state if r is not None else None, item.wheel, item.speed,
                               (dc.proc_w, dc.proc_h), y_top, ms, copy=True, info=info)
            if item.rec is not None:
                d = debug_row(r) if r is not None else {}
                try:
                    item.rec.write(item.rec_idx, item.rec_t, item.wheel, item.speed,
                                   original=item.frame, overlay=ovl, debug=d)
                except Exception as e:  # noqa: BLE001  a bundle error must not stop the stream
                    self.status.message = f"recorder: {e}"
            now = time.perf_counter()
            if self._out_q.qsize() > 2 and now - last_jpeg < 0.2:
                continue                              # catching up: skip stream frames, not bundle frames
            last_jpeg = now
            h, w = ovl.shape[:2]
            if w > self.cfg.stream_width:
                ovl = cv2.resize(ovl, (self.cfg.stream_width, round(h * self.cfg.stream_width / w)),
                                 interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", ovl, [cv2.IMWRITE_JPEG_QUALITY, self.cfg.jpeg_quality])
            if ok:
                with self._jpeg_cond:
                    self._jpeg, self._jpeg_seq = buf.tobytes(), self._jpeg_seq + 1
                    self._jpeg_cond.notify_all()
        with self._jpeg_cond:
            self._jpeg_cond.notify_all()

    def _close_rec(self, rec: RaceRecorder) -> None:
        meta = dict(self._rec_meta)
        try:
            rec.close(meta)
        except Exception as e:  # noqa: BLE001
            self.status.message = f"recorder close: {e}"
            return
        self.status.message = f"saved {rec.dir.name}"

    def _watchdog_loop(self) -> None:
        stat_wall = time.perf_counter()
        while not self._stop.wait(0.05):
            now = time.perf_counter()
            mode = self.status.mode
            if mode in ("manual", "race"):
                if self.cfg.require_client and now - self._client_wall > self.cfg.client_timeout_s:
                    self.kill("client lost")
                    continue
                if now - self._last_frame_wall > self.cfg.frame_timeout_s:
                    with self._lock:
                        self._send(self.status.wheel, 0.0)
                        self.status.watchdog = True
            if now - stat_wall >= 1.0:                  # 1 s stats: fps and control-thread ms
                ms, self._ms = self._ms, []
                self.status.fps = round(len(ms) / (now - stat_wall), 1)
                self.status.proc_ms = round(float(np.median(ms)), 2) if ms else 0.0
                stat_wall = now

    # ---------------- bundles ----------------
    def bundles(self) -> list[dict]:
        root = self.cfg.races_dir
        out = []
        for d in sorted(root.glob("web_*"), key=lambda p: p.stat().st_mtime, reverse=True):
            if (d / "summary.json").exists():
                out.append({"id": d.name, "files": sorted(p.name for p in d.iterdir() if p.is_file())})
        return out

    def bundle_zip(self, name: str) -> Path:
        d = (self.cfg.races_dir / name).resolve()
        if d.parent != self.cfg.races_dir.resolve() or not d.name.startswith("web_") or not d.is_dir():
            raise FileNotFoundError(name)
        z = d.with_suffix(".zip")
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(d.iterdir()):
                if p.is_file():
                    zf.write(p, f"{d.name}/{p.name}")
        return z
