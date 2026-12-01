"""Run the stage-3a pipeline on a recorded FPV video (Gate 2a).

    python -m app.run_video data/raw/sample_fpv.mp4 [--out races/<id>] [--pd-config file.yaml]

Per frame: detector (with the filter's prior) -> alpha-beta filter -> PD -> overlay
-> recorder. Writes original.mp4 (a copy of the source), overlay.mp4, telemetry.csv
(time,frame,wheel,speed; one row per source frame), debug.csv and summary.json.
Timestamps are the source's per-frame times (the recordings are variable frame rate).
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.control.pd_image import Command, PDImageConfig, PDImageController
from app.telemetry.overlay import draw_overlay
from app.telemetry.recorder import RaceRecorder
from app.vision.lane_detector import Detection, DetectorConfig, LaneDetector
from app.vision.lane_filter import LaneFilter
from app.vision.lane_state import LaneState


@dataclass
class StepResult:
    state: LaneState | None
    det: Detection
    cmd: Command
    ms: dict[str, float]


class Pipeline:
    """Frame + capture time -> lane state + command. Reused by the sim/web loops later."""

    def __init__(self, det_cfg: DetectorConfig | None = None, pd_cfg: PDImageConfig | None = None):
        self.det_cfg = det_cfg or DetectorConfig.from_yaml()
        self.detector = LaneDetector(self.det_cfg)
        self.filter = LaneFilter(self.det_cfg)
        self.controller = PDImageController.for_detector(self.det_cfg, pd_cfg)

    def step(self, frame: np.ndarray, t: float) -> StepResult:
        t0 = time.perf_counter()
        det = self.detector.detect(frame, t, self.filter.prior(t))
        t1 = time.perf_counter()
        state = self.filter.update(det, t)
        t2 = time.perf_counter()
        cmd = self.controller.step(state, t)
        t3 = time.perf_counter()
        ms = {"det": (t1 - t0) * 1e3, "filt": (t2 - t1) * 1e3, "ctrl": (t3 - t2) * 1e3}
        ms["total"] = (t3 - t0) * 1e3
        return StepResult(state, det, cmd, ms)


def debug_row(r: StepResult) -> dict:
    s = r.state
    d = {"ms_detect": r.ms["det"], "ms_filter": r.ms["filt"], "ms_control": r.ms["ctrl"],
         "ms_total": r.ms["total"], "u": r.cmd.u, "e_far": r.cmd.e_far}
    if s is not None:
        d.update(lateral_err=s.lateral_err, heading_err=s.heading_err,
                 kappa_near=s.curvature_ahead[0], kappa_mid=s.curvature_ahead[1],
                 kappa_far=s.curvature_ahead[2], lane_width=s.lane_width,
                 confidence=s.confidence, tier=s.fallback_tier,
                 vis_left=s.visible[0], vis_centre=s.visible[1], vis_right=s.visible[2])
    return d


def run(src: Path, out: Path, pd_cfg: PDImageConfig | None = None, max_frames: int | None = None,
        overlay: bool = True) -> dict:
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise FileNotFoundError(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    size = (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    pipe = Pipeline(pd_cfg=pd_cfg)
    dc = pipe.det_cfg
    y_top = dc.scan_top * dc.proc_h
    wall = time.perf_counter()
    rec = RaceRecorder(out, fps, size, original_src=src if max_frames is None else None,
                       write_overlay=overlay)
    i = 0
    try:
        while max_frames is None or i < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            r = pipe.step(frame, t)
            ovl = (draw_overlay(frame, r.state, r.cmd.wheel, r.cmd.speed, (dc.proc_w, dc.proc_h), y_top,
                                {"det": r.ms["det"], "all": r.ms["total"]}, copy=False)
                   if overlay else None)
            rec.write(i, t, r.cmd.wheel, r.cmd.speed,
                      original=frame if max_frames is not None else None,  # only when not copied
                      overlay=ovl, debug=debug_row(r))
            i += 1
    finally:
        cap.release()
        summary = rec.close({"mode": "video", "source": src.name, "controller": "pd_image",
                             "source_fps_nominal": round(fps, 3),
                             "wall_s": round(time.perf_counter() - wall, 2)})
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, help="output folder (default races/video_<stem>)")
    ap.add_argument("--pd-config", type=Path, help="YAML with PDImageConfig overrides")
    ap.add_argument("--max-frames", type=int, help="stop early (original.mp4 is then re-encoded)")
    ap.add_argument("--no-overlay", action="store_true", help="skip overlay.mp4 (timing runs)")
    a = ap.parse_args()
    out = a.out or Path("races") / f"video_{a.video.stem}"
    pd_cfg = PDImageConfig.from_yaml(a.pd_config) if a.pd_config else None
    s = run(a.video, out, pd_cfg, a.max_frames, overlay=not a.no_overlay)
    print(f"{out}: {s['frames']} frames, {s['duration_s']} s, proc p50 {s['proc_ms_p50']} ms "
          f"p95 {s['proc_ms_p95']} ms, tiers {s['tier_counts']}, wall {s['wall_s']} s")


if __name__ == "__main__":
    main()
