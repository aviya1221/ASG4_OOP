"""`RealCar(CarInterface)`: the physical car over its WiFi (S13).

    car = RealCar()                       # joins nothing: the laptop must already be on the car AP
    f = car.get_frame()                   # newest new frame or None (never blocks)
    car.wait_frame(0.1)                   # block until a new frame (call it outside any car lock)
    car.set_control(wheel, speed)         # wheel 0..100 (50 straight), speed 0..100; sent at once
    car.stop()                            # neutral burst, stop the keepalive and the capture worker

Video: `FrameSource` (capture.py) decodes in a worker process and keeps only the newest frame;
`get_frame` returns it once (frame, t, idx) with t = `perf_counter` seconds at frame arrival (the
closest laptop time to capture; S13a: glass -> arrival ~151 ms p50). Older frames are dropped, never
queued: `stats()` counts them. Unlike a video file, `None` means "no new frame yet", not "end".

Control (S13a §4): every `set_control` sends a packet immediately (a fixed tick adds up to 50 ms), and a
keepalive thread repeats it at 20 Hz, because the car stops ~1 s after the last packet. The keepalive has
its own dead man: if `set_control` was not called for `deadman_s` (0.3 s), it sends neutral, so a hung
control loop can never keep the last command alive until the car's 1 s failsafe. Speed 0 is exact
neutral (CH2 0x80), which brakes the car in < 0.25 s; the mapping never sends reverse (CH2 < 0x80).
`set_control` only maps, stores and sends one datagram under a small lock, so a caller holding the
session's car lock (kill, watchdog) is never blocked by video.
"""
from __future__ import annotations

import socket
import threading
import time

import numpy as np

from app.real.capture import FrameSource
from app.real.config import RealCarConfig
from app.real.protocol import NEUTRAL, NEUTRAL_PACKET, control_packet


class RealCar:
    live = True          # loops: None from get_frame means "wait", not "end of stream"
    fps = 25.0           # S13a: 25.0 fps live (recorder fps)

    def __init__(self, cfg: RealCarConfig | None = None, start: bool = True):
        self.cfg = cfg or RealCarConfig.from_yaml()
        self.map = self.cfg.mapping
        link = self.cfg.link
        self._dst = (link.car_ip, link.car_ctl_port)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._lock = threading.Lock()
        self._pkt = NEUTRAL_PACKET
        self._ch = (NEUTRAL, NEUTRAL)
        self._last_set = 0.0                    # wall time of the last set_control (0 = never)
        self._closed = threading.Event()
        self.sent = 0
        self.send_errors = 0
        self.deadman_trips = 0
        self._deadman_on = False
        self._frames = 0
        self._dropped = 0
        self._last_seq = 0
        self._age_ms: list[float] = []
        self.src = FrameSource(link, start=start)
        self._ka = threading.Thread(target=self._keepalive, name="realcar-keepalive", daemon=True)
        self._ka.start()

    # ---------------- control ----------------
    def set_control(self, wheel: float, speed: float) -> None:
        if self._closed.is_set():
            return
        ch1, ch2 = self.map.channels(wheel, speed)
        pkt = control_packet(ch1, ch2)
        with self._lock:
            self._pkt, self._ch = pkt, (ch1, ch2)
            self._last_set = time.perf_counter()
            self._deadman_on = False
            self._send(pkt)

    def set_raw(self, steer_off: int, throttle_off: int) -> None:
        """System ID only: CH1 = 0x80 + steer_trim + steer_off, CH2 = 0x80 + throttle_off, bypassing the
        percentage mapping. The no-reverse clamp still holds (throttle_off < 0 -> neutral)."""
        if self._closed.is_set():
            return
        ch1 = max(0, min(255, NEUTRAL + self.map.steer_trim + int(steer_off)))
        ch2 = max(NEUTRAL, min(255, NEUTRAL + int(throttle_off)))
        with self._lock:
            self._pkt, self._ch = control_packet(ch1, ch2), (ch1, ch2)
            self._last_set = time.perf_counter()
            self._deadman_on = False
            self._send(self._pkt)

    def _send(self, pkt: bytes) -> None:
        try:
            self._sock.sendto(pkt, self._dst)
            self.sent += 1
        except OSError:
            self.send_errors += 1               # WiFi dropped: the keepalive keeps trying, car fails safe

    def _keepalive(self) -> None:
        period = 1.0 / self.cfg.link.keepalive_hz
        next_check = time.perf_counter() + 0.5
        while not self._closed.wait(period):
            with self._lock:
                stale = time.perf_counter() - self._last_set > self.cfg.link.deadman_s
                if stale and not self._deadman_on:
                    self._deadman_on = True
                    if self._ch != (self.map.ch1(50.0), NEUTRAL):
                        self.deadman_trips += 1
                self._send(self._neutral() if stale else self._pkt)
            if time.perf_counter() >= next_check:
                next_check = time.perf_counter() + 0.5
                try:
                    self.src.check()
                except Exception:  # noqa: BLE001  a restart failure must not stop the keepalive
                    pass

    def _neutral(self) -> bytes:
        return control_packet(self.map.ch1(50.0), NEUTRAL)

    @property
    def channels(self) -> tuple[int, int]:
        """(CH1, CH2) the keepalive is sending now."""
        with self._lock:
            stale = time.perf_counter() - self._last_set > self.cfg.link.deadman_s
            return (self.map.ch1(50.0), NEUTRAL) if stale else self._ch

    # ---------------- video ----------------
    def get_frame(self) -> tuple[np.ndarray, float, int] | None:
        r = self.src.read()
        if r is None:
            return None
        img, t_rx, _t_dec, fidx, seq = r
        if self._last_seq:
            self._dropped += max(0, seq - self._last_seq - 1)
        self._last_seq = seq
        self._frames += 1
        self._age_ms.append((time.perf_counter() - t_rx) * 1e3)
        if len(self._age_ms) > 500:
            del self._age_ms[:250]
        return img, t_rx, fidx

    def wait_frame(self, timeout: float = 0.1) -> bool:
        """Block (polling shared memory every ms) until a frame newer than the last returned one exists."""
        end = time.perf_counter() + timeout
        while self.src.latest_seq() == self.src.last_seq:
            if self._closed.is_set() or time.perf_counter() >= end:
                return False
            time.sleep(0.001)
        return True

    # ---------------- lifecycle / telemetry ----------------
    def stop(self) -> None:
        if self._closed.is_set():
            return
        with self._lock:
            for _ in range(3):
                self._send(self._neutral())
            self._ch = (self.map.ch1(50.0), NEUTRAL)
        self._closed.set()
        self._ka.join(1.0)
        self.src.close()
        self._sock.close()

    def stats(self) -> dict:
        """Telemetry for the status line: frames, drops between steps, frame age p50 / p95 (ms), link."""
        a = sorted(self._age_ms)
        q = (lambda p: round(a[min(len(a) - 1, int(p * len(a)))], 1)) if a else (lambda p: None)
        d = {"rc_frames": self._frames, "rc_dropped": self._dropped, "rc_age_p50_ms": q(.5),
             "rc_age_p95_ms": q(.95), "rc_ch": list(self.channels), "rc_sent": self.sent,
             "rc_send_errors": self.send_errors, "rc_deadman_trips": self.deadman_trips}
        d.update({f"rc_{k}": v for k, v in self.src.counters().items()})
        return d
