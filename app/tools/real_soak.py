"""Soak + latency check of the RealCar video path without the car (S13).

    python -m app.tools.real_soak [--aus data/raw/s13a/car_floor1_aus.bin | --synthetic] [--seconds 75]

A `FakeCar` on localhost streams the frames (a car_floor.py recording, or synthetic frames that carry their
own index) in the car's UDP format at 25 fps. `RealCar` receives them through the capture worker; the main
loop does what the race loop does: wait_frame -> get_frame -> real pixel reads (Pipeline.step on every
frame, plus a kept 160x90 copy so the heap keeps churning). Reports frames, drops, worker restarts and the
delay the laptop side adds: last UDP fragment sent -> frame returned by get_frame (reassembly + decode +
shared memory + wait), p50 / p95 / max, and the decoder hold-back (sent frames not yet delivered).
With --synthetic every delivered image is checked against its index (stale or misordered = error).
JSON -> --out (default prints only)."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

from app.pipeline import Pipeline
from app.real.config import CommandMap, LinkConfig, RealCarConfig
from app.real.fake_car import FakeCar, frames_from_aus, read_marker, synthetic_frames
from app.real.real_car import RealCar


def q(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p * len(xs)))], 2) if xs else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aus", type=Path, default=Path("data/raw/s13a/car_floor1_aus.bin"))
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--seconds", type=float, default=75.0)
    ap.add_argument("--video-port", type=int, default=31234)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    frames = synthetic_frames(250, 1280, 720) if a.synthetic else frames_from_aus(a.aus)
    fake = FakeCar(frames, loop=True)
    cfg = RealCarConfig(LinkConfig(car_ip="127.0.0.1", car_cmd_port=fake.cmd_port, local_cmd_port=0,
                                   car_ctl_port=fake.ctl_port, video_port=a.video_port), CommandMap())
    car = RealCar(cfg)
    pipe = Pipeline()
    lat, step_ms, kept, bad_marker, holdback = [], [], [], 0, []
    n = 0
    t0 = time.perf_counter()
    try:
        while time.perf_counter() - t0 < a.seconds:
            if not car.wait_frame(0.5):
                continue
            f = car.get_frame()
            if f is None:
                continue
            img, t, idx = f
            now = time.perf_counter()
            if idx in fake.sent_at:
                lat.append((now - fake.sent_at[idx]) * 1e3)
            holdback.append(fake.n_sent - 1 - idx)
            if a.synthetic and read_marker(img) != idx % len(frames):
                bad_marker += 1
            w0 = time.perf_counter()
            r = pipe.step(img, t)
            car.set_control(r.cmd.wheel, 0.0)              # exercise the control path; speed 0 on the bench
            step_ms.append((time.perf_counter() - w0) * 1e3)
            kept.append(cv2.resize(img, (160, 90)).astype(np.float32))
            n += 1
    finally:
        st = car.stats()
        car.stop()
        fake.close()
    wall = time.perf_counter() - t0
    out = {"source": "synthetic 1280x720" if a.synthetic else str(a.aus), "seconds": round(wall, 1),
           "frames_sent": fake.n_sent, "frames_got": n, "fps_got": round(n / wall, 2),
           "added_ms": {"p50": q(lat, .5), "p95": q(lat, .95), "max": q(lat, 1.0)},
           "holdback_frames": {"p50": q(holdback, .5), "max": max(holdback) if holdback else None},
           "pipeline_ms": {"p50": q(step_ms, .5), "p95": q(step_ms, .95)},
           "bad_marker": bad_marker if a.synthetic else None, "controls_received": len(fake.controls),
           **{k: v for k, v in st.items() if k in ("rc_dropped", "rc_age_p50_ms", "rc_age_p95_ms", "rc_decoded",
                                                  "rc_incomplete", "rc_decode_errors", "rc_worker_restarts",
                                                  "rc_send_errors")}}
    print(json.dumps(out, indent=1))
    if a.out:
        a.out.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
