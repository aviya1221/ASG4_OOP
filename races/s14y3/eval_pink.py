"""S14y3: run the synthetic pink-plastic scenes through every distinct detector config of the S15d
profiles (the board check is in eval_offboard.py). python races/s14y3/eval_pink.py [--quick]  -> races/s14y3/eval_all.csv (eval_quick.csv)

Per scene and config: start-up on the plain board (same colour / light / flutes, 6 frames, the car starts
on the board: polarity vote + paper_guard reference), then 3 noisy test frames:
  lock    share of test frames with a lane;  t0 = share at tier 0
  err     max centre error, lane widths (scenes with ink)
  false   blank version of the scene (no ink): share of frames with a lane (should be 0)
  fink    blank version: share of scan-band pixels the detector calls line paint (texture -> ink)"""
from __future__ import annotations

import csv
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from pink_plastic import BASE, Scene, hsv2bgr, plain, render      # noqa: E402

from app.control.profiles import load_profiles                       # noqa: E402
from app.tests.synthetic_road import MARKER                          # noqa: E402
from app.vision.lane_detector import DetectorConfig, LaneDetector    # noqa: E402

OUT = Path(__file__).parent
PROFILES, DEFAULT = load_profiles()


def configs() -> dict[str, DetectorConfig]:
    seen: dict[str, tuple[list, DetectorConfig]] = {}
    for n, p in PROFILES.items():
        o = DetectorConfig.overrides(p.config)
        key = repr(sorted(o.items()))
        if key not in seen:
            seen[key] = ([], replace(DetectorConfig.from_yaml(), **o))
        seen[key][0].append(n)
    return {"/".join(v[0][:2]) + ("+" if len(v[0]) > 2 else ""): v[1] for v in seen.values()}


BLUE150, BLUE122 = hsv2bgr(110, 150, 200), hsv2bgr(110, 122, 210)


def scenes(quick=False) -> dict[str, Scene]:
    S: dict[str, Scene] = {}
    # Q1 substitute: board colour as the car camera might read it (AWB / lamp), black and blue ink
    for h in (170, 176, 1, 6, 10, 14):
        for s in (30, 55, 80, 110, 140):
            for ink, nm in ((MARKER, "black"), (BLUE150, "blue150"), (BLUE122, "blue122")):
                if quick and (s not in (55, 110) or h not in (176, 10)):
                    continue
                S[f"col H{h} S{s} {nm}"] = Scene(pink=(h, s, 235), ink=ink)
    for v in (150, 190):                                     # darker room / exposure
        S[f"col H176 S80 V{v} black"] = Scene(pink=(176, 80, v))
    # Q2 flutes (along / 30 deg / across) and glare
    for deg in (0, 30, 90):
        for a in (0.01, 0.03, 0.06, 0.12, 0.25, 0.45):
            for pitch in ((0.08,) if quick else (0.06, 0.08, 0.10)):
                S[f"flute {deg}deg a{a} p{pitch}"] = Scene(flute_amp=a, flute_deg=deg, flute_pitch=pitch)
        for r in (0.3, 0.6):
            S[f"flute {deg}deg ridge{r}"] = Scene(flute_ridge=r, flute_deg=deg)
    S["flute 0deg a0.12 warm S110"] = Scene(pink=(1, 110, 235), flute_amp=0.12)
    S["flute 0deg a0.12 blue150"] = Scene(flute_amp=0.12, ink=BLUE150)
    for g in (0.4, 0.7, 0.95):
        S[f"glare rows Z2 g{g}"] = Scene(glare=("rows", 2.0, 0.6, g))
        S[f"glare rows Z0.6 g{g}"] = Scene(glare=("rows", 0.6, 0.3, g))
        for x in (-0.4, 0.3, 0.8):
            S[f"glare cols X{x} g{g}"] = Scene(glare=("cols", x, 0.15, g))
    S["glare cols X0.3 g0.95 blue122"] = Scene(glare=("cols", 0.3, 0.15, 0.95), ink=BLUE122)
    S["glare rows Z2 g0.95 blue122"] = Scene(glare=("rows", 2.0, 0.6, 0.95), ink=BLUE122)
    # Q3 ink on plastic: glossy (lighter) marker, thin lines
    for iv in (60, 90, 120, 140):
        for w in (1.0, 0.5):
            S[f"ink V{iv} w{w}"] = Scene(ink=(iv, iv, iv), ink_w=w)
    S["ink V25 w0.5"] = Scene(ink_w=0.5)
    S["ink V25 w0.3"] = Scene(ink_w=0.3)
    # Q4 label, board edges, seams
    for x, z in ((1.5, 1.5), (0.9, 1.2), (0.0, 1.5), (-1.2, 0.8), (0.4, 0.6)):
        for bars in ("along", "across"):
            S[f"label X{x} Z{z} {bars}"] = Scene(label=(x, z, bars))
    for fl, nm in (((20, 61, 167), "cool"), ((16, 79, 193), "warm"), ((20, 15, 200), "lightgrey")):
        for z in (2.0, 4.0, 7.0):
            S[f"edge far Z{z} {nm}"] = Scene(edge=("far", z), floor=fl)
        for x in (1.6, -1.2, 1.4):
            S[f"edge side X{x} {nm}"] = Scene(edge=("side", x), floor=fl)
    S["edge far Z4 warm pinkwarm"] = Scene(edge=("far", 4.0), floor=(16, 79, 193), pink=(1, 110, 235))
    S["edge side X1.4 warm salmon H8"] = Scene(edge=("side", 1.4), floor=(16, 79, 193), pink=(8, 90, 235))
    for kind, pos in (("across", 1.0), ("across", 3.0), ("along", 0.8), ("along", -0.2), ("along", 0.3)):
        S[f"seam {kind} {pos}"] = Scene(seam=(kind, pos))
    # everything at once (worst plausible)
    S["combo flutes0.06+glare+label+edge"] = Scene(flute_amp=0.06, glare=("cols", 0.3, 0.15, 0.7),
                                                  label=(0.9, 1.2, "along"), edge=("far", 4.0))
    return S


_cache: dict = {}


def frames(sc: Scene, n: int, seed0: int):
    """n noisy copies of one clean render (the render is cached; only the camera noise differs)."""
    key = repr(replace(sc, noise=0, seed=0))
    if key not in _cache:
        _cache[key] = render(replace(sc, noise=0))
    img, centre = _cache[key]
    out = []
    for i in range(n):
        nz = np.random.default_rng(seed0 + i).normal(0, sc.noise, img.shape)
        out.append((np.clip(img + nz, 0, 255).astype(np.uint8), centre))
    return out


def run_one(cfg: DetectorConfig, sc: Scene) -> dict:
    det = LaneDetector(cfg)
    for img, _ in frames(plain(sc) if sc.ink is not None else plain(replace(sc, ink=MARKER)), 6, 100):
        det.detect(img)
    pol = det.polarity
    r = {"polarity": pol}
    if sc.ink is not None:
        locks, t0, err = 0, 0, 0.0
        for img, centre in frames(sc, 3, 200):
            d = det.detect(img)
            if d.state is not None and det.polarity == "dark_on_light":
                locks += 1
                t0 += d.state.fallback_tier == 0
                ys = d.rows.astype(float)
                err = max(err, float(np.abs(np.polyval(d.state.center_poly, ys) - centre(ys)).max()
                                     / cfg.width_at(ys).min()))
        r.update(lock=locks / 3, t0=t0 / 3, err=round(err, 3))
    # blank version: same start-up (board with lines), then the blank textured board
    det2 = LaneDetector(cfg)
    for img, _ in frames(plain(replace(sc, ink=MARKER)), 6, 100):
        det2.detect(img)
    fl, fink = 0, []
    for img, _ in frames(replace(sc, ink=None), 3, 300):
        d = det2.detect(img)
        fl += d.state is not None
        p = det2.preprocess(img)
        hsv = cv2.cvtColor(p[det2.band_idx.ravel()], cv2.COLOR_BGR2HSV)
        line, _ = det2._paint_masks(hsv, hsv)
        fink.append(float((line > 0).mean()))
    r.update(false=fl / 3, fink=round(max(fink), 4))
    return r


def _work(arg):
    names, quick = arg
    cfgs, S = configs(), scenes(quick)
    out = []
    for name in names:
        for cn, cfg in cfgs.items():
            out.append({"scene": name, "config": cn, **run_one(cfg, S[name])})
    print("chunk done", len(names), flush=True)
    return out


def main():
    quick = "--quick" in sys.argv
    cfgs, S = configs(), scenes(quick)
    rows = []
    print(f"{len(S)} scenes x {len(cfgs)} configs: {list(cfgs)}", flush=True)
    from concurrent.futures import ProcessPoolExecutor
    names = list(S)
    chunks = [names[i::8] for i in range(8)]
    with ProcessPoolExecutor(8) as ex:
        for part in ex.map(_work, [(c, quick) for c in chunks]):
            rows += part
    order = {n: i for i, n in enumerate(names)}
    rows.sort(key=lambda r: (order[r["scene"]], r["config"]))
    keys = ["scene", "config", "polarity", "lock", "t0", "err", "false", "fink"]
    with open(OUT / ("eval_quick.csv" if quick else "eval_all.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})
    # board check (Q6): eval_offboard.py (static texture: the per-frame noise here reads as motion)
    print("done", len(rows))


if __name__ == "__main__":
    main()
