"""Labels for the pink track clip (S14y7): friend's car, hand-driven, 640x360, 25 fps, no telemetry.

Usage:
    python -m app.tools.label_pink                       # write data/frames_pink/labels.json
    python -m app.tools.label_pink --sheet               # also check sheets (local only, people visible)
    python -m app.tools.label_pink --bundle              # debug.csv (frame, time at 25 fps) for replay_race
    python -m app.tools.label_pink --eval <cfg.yaml> ... [--light warm,cold,dark,bright] [--frames]

Differences from label_board (S13d): the dashed centre is a POLYLINE typed off gridded raw frames (no detector
drawn), because on the elbows of this track it is not one x per row. The error is the distance on the ground,
in lane widths, from the fitted centre at the label rows to that polyline (flat dashes make the row distance
meaningless), with one fixed camera model read off the labelled frames' edge lines (SCORE_WIDTH), so it does not
depend on the candidate's own width estimate and no board size is needed. A frame is WRONG when a judged row is
more than WRONG_LW off. `hidden` = the dashed line is out of view (car at the board's edge, or along one line):
a centre inside the image there is a false lock, no lane (or a centre out of view) is right.

Split, fixed before any tuning: the frames named in the card and their time neighbours (CAL_BLOCKS) are
calibration, everything else is hold-out. Frames: every 26th / 52nd (systematic) plus frames where race_default's
centre jumps against its neighbours (enriched), so the shares compare configs, they are not the clip's error rate.
The detector runs on every frame in order (its polarity / paper / hue start-up needs the first frames).
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

CLIP = Path("races/pink_friend_20261213")
OUT = Path("data/frames_pink")
LABELS = OUT / "labels.json"
FPS = 25.0
ROWS = (335, 290, 245)
SCORE_WIDTH = (1.78, 185.0)     # w(y) = a * (y - y0) px, from both edge lines of f0 / f676 / f1118
WRONG_LW = 0.5
CAL_BLOCKS = ((0, 51), (130, 180), (380, 430), (780, 800), (1100, 1273))
HIDDEN = (143, 156, 169, 195, 409, 426, 846, 1023)
# dashed centre line, near to far, (x, y) proc px
CENTRE: dict[int, list[tuple[int, int]]] = {
    0: [(349, 335), (340, 285), (333, 260), (325, 237), (328, 222)],
    37: [(338, 308), (334, 290), (333, 272), (333, 256), (340, 246), (360, 237), (400, 229)],
    39: [(340, 318), (334, 278), (333, 260), (341, 247), (362, 238), (402, 230)],
    390: [(466, 358), (495, 317), (508, 298), (536, 283), (560, 280), (612, 277)],
    403: [(408, 358), (432, 337), (460, 332), (495, 321), (532, 317), (568, 313), (605, 306), (640, 300)],
    780: [(402, 352), (430, 338), (450, 311), (494, 280), (510, 266), (525, 257), (540, 243), (553, 232), (565, 217)],
    793: [(85, 352), (135, 318), (145, 284), (170, 262), (185, 245), (200, 225)],
    1108: [(315, 325), (298, 285), (291, 265), (303, 248), (320, 241), (345, 238), (400, 235)],
    1118: [(313, 350), (295, 295), (289, 270), (300, 251), (320, 243), (345, 239), (410, 235)],
    1131: [(284, 335), (291, 291), (305, 274), (333, 259), (355, 254), (398, 248), (450, 245), (500, 237)],
    1144: [(275, 357), (283, 332), (304, 305), (320, 287), (342, 277), (366, 270), (418, 261), (480, 256), (535, 245)],
    1170: [(288, 330), (338, 300), (382, 273), (420, 252), (450, 234), (480, 215)],
    1222: [(0, 270), (42, 254), (58, 247), (80, 240), (95, 234), (130, 216)],
    59: [(640, 294), (570, 291), (500, 279), (458, 270), (425, 262), (400, 254), (383, 247), (365, 240), (345, 231)],
    78: [(640, 346), (598, 335), (533, 320), (467, 299), (430, 284), (396, 270), (376, 259), (360, 251), (340, 242)],
    111: [(640, 326), (605, 312), (598, 300), (562, 287), (530, 275), (505, 261), (475, 248), (455, 242), (430, 239)],
    248: [(640, 341), (617, 334), (576, 316), (536, 297), (543, 287), (555, 281), (590, 273), (625, 269)],
    285: [(640, 342), (617, 335), (576, 317), (536, 297), (543, 287), (555, 281), (590, 273), (625, 269)],
    338: [(431, 352), (396, 308), (385, 290), (374, 270), (367, 255), (376, 244), (402, 238), (430, 234)],
    364: [(406, 358), (432, 335), (452, 313), (494, 288), (520, 279), (548, 267), (565, 260), (590, 255)],
    442: [(640, 318), (630, 308), (610, 287), (588, 272), (565, 258), (540, 246), (520, 240)],
    468: [(640, 349), (600, 325), (557, 302), (515, 285), (487, 273), (452, 261), (430, 255), (400, 251), (355, 249), (290, 247), (235, 244)],
    486: [(597, 327), (560, 313), (520, 298), (488, 289), (432, 279), (365, 275), (300, 271), (200, 263), (150, 257), (105, 250), (75, 244)],
    520: [(246, 350), (250, 308), (251, 290), (248, 273), (222, 261), (212, 252), (185, 247)],
    569: [(475, 341), (489, 315), (502, 303), (520, 293), (543, 286), (565, 280), (618, 270)],
    598: [(540, 358), (567, 331), (587, 311), (605, 301), (640, 294)],
    607: [(586, 358), (600, 336), (620, 320)],
    676: [(278, 357), (290, 325), (300, 298), (309, 268), (314, 258), (322, 247), (332, 241), (355, 235)],
    729: [(120, 360), (150, 345), (205, 315), (272, 280), (290, 266), (315, 254), (333, 239), (352, 225)],
    746: [(552, 357), (508, 304), (475, 271), (455, 254), (444, 238), (460, 228)],
    755: [(640, 337), (605, 311), (562, 282), (538, 261), (532, 246), (560, 243), (580, 231)],
    770: [(338, 334), (401, 300), (422, 284), (462, 264), (478, 254), (497, 246), (510, 237), (525, 228)],
    853: [(640, 308), (595, 300), (565, 290), (498, 276), (480, 270), (440, 260), (415, 251), (393, 247)],
    884: [(540, 355), (517, 343), (487, 320), (433, 290), (416, 275), (402, 265), (388, 257), (355, 248)],
    910: [(515, 357), (470, 345), (430, 333), (445, 317), (405, 305), (370, 300), (370, 291), (310, 281), (280, 276), (220, 270), (165, 266), (90, 258), (25, 250)],
    962: [(113, 352), (120, 310), (125, 285), (135, 267), (155, 260), (200, 251), (260, 244)],
    988: [(130, 340), (150, 310), (168, 290), (197, 278), (213, 273), (260, 264), (330, 255), (395, 251)],
    995: [(143, 328), (190, 307), (213, 299), (277, 284), (307, 279), (375, 270), (450, 266), (545, 263)],
    1014: [(475, 357), (512, 350), (565, 335), (600, 328), (640, 323)],
    1034: [(640, 265), (617, 256), (590, 246), (570, 238), (555, 230)],
    1066: [(582, 357), (530, 333), (478, 311), (458, 299), (406, 272), (398, 265), (380, 252), (373, 244), (364, 236)],
}


def is_cal(i: int) -> bool:
    return any(a <= i <= b for a, b in CAL_BLOCKS)


def build() -> dict:
    frames = {}
    for i in sorted([*CENTRE, *HIDDEN]):
        frames[f"{i:04d}"] = {"split": "calibration" if is_cal(i) else "holdout",
                              "hidden": i in HIDDEN, "centre": CENTRE.get(i)}
    return {"proc_size": [640, 360], "rows": list(ROWS), "score_width": list(SCORE_WIDTH), "wrong_lw": WRONG_LW,
            "source": f"{CLIP.as_posix()}/original.mp4 (local only), decode index; S14y7", "frames": frames}


def _ground(x, y) -> np.ndarray:
    """Proc px -> (X, Z) on the ground in lane widths for SCORE_WIDTH (X from the image centre)."""
    a, y0 = SCORE_WIDTH
    w = np.maximum(a * (np.asarray(y, float) - y0), 1e-3)
    return np.column_stack([(np.asarray(x, float) - 320.0) / w, FOCAL / w])


FOCAL = 278.0       # px: hfov 98 deg at 640 px (car_real.yaml); Z = f / w(y) in lane widths


def _leaves(label: list) -> bool:
    """The labelled line's far end leaves through the image side (so every farther row is judged too)."""
    return not 5 < label[-1][0] < 635


def line_dist(px: np.ndarray, label: list) -> np.ndarray:
    """Ground distance (lane widths) of image points (x, y) to the label polyline, its near end extended."""
    p = _ground(*np.array(label, float).T)
    d0 = (p[0] - p[1]) / max(np.hypot(*(p[0] - p[1])), 1e-9)
    p = np.vstack([p[0] + 3.0 * d0, p])
    if _leaves(label):
        p = np.vstack([p, p[-1] + 3.0 * (p[-1] - p[-2]) / max(np.hypot(*(p[-1] - p[-2])), 1e-9)])
    q = _ground(px[:, 0], px[:, 1])
    a, ab = p[:-1], np.diff(p, axis=0)
    t = np.clip(((q[:, None] - a) * ab).sum(2) / np.maximum((ab * ab).sum(1), 1e-12), 0.0, 1.0)
    return np.hypot(*np.moveaxis(q[:, None] - (a + t[..., None] * ab), 2, 0)).min(axis=1)


def score(poly, lab: dict) -> dict:
    """poly = centre x(y) or None. kind: ok / wrong / miss (visible), right / false (hidden); err per row."""
    if lab["hidden"]:
        if poly is None:
            return {"kind": "right", "err": {}}
        x = np.polyval(poly, np.array(ROWS[:2], float))
        return {"kind": "false" if ((x >= 0) & (x < 640)).any() else "right", "err": {}}
    if poly is None:
        return {"kind": "miss", "err": {}}
    top = min(y for _, y in lab["centre"])
    # rows beyond the labelled far end are not judged, unless the line leaves the image there
    rows = [y for y in ROWS if y >= top - 3 or _leaves(lab["centre"])]
    e = line_dist(np.array([[np.polyval(poly, y), y] for y in rows], float), lab["centre"])
    return {"kind": "wrong" if e.max() > WRONG_LW else "ok", "err": dict(zip(rows, e.tolist()))}


def relight(frame: np.ndarray, name: str) -> np.ndarray:
    """The race light is unknown: the clip's frames with another white balance / exposure (gain per BGR)."""
    gain = {"": (1, 1, 1), "warm": (0.75, 0.95, 1.12), "cold": (1.15, 1.0, 0.8),
            "dark": (0.55, 0.55, 0.55), "bright": (1.35, 1.35, 1.35)}[name]
    if not name:
        return frame
    return np.clip(frame.astype(np.float32) * np.array(gain, np.float32), 0, 255).astype(np.uint8)


def run(cfg: Path, light: str = "") -> dict[int, dict]:
    """{labelled frame: raw centre, filter centre, edge-tracker mode} with the whole clip run in order."""
    from app.pipeline import Pipeline
    from app.web.server import controller_cfgs
    pipe = Pipeline(**controller_cfgs(cfg, "pd"))
    cap = cv2.VideoCapture(str(CLIP / "original.mp4"))
    want, out, i = {*CENTRE, *HIDDEN}, {}, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        st = pipe.step(relight(f, light), i / FPS)
        if i in want:
            out[i] = {"raw": None if st.det.state is None else st.det.state.center_poly,
                      "filt": None if st.state is None else st.state.center_poly, "mode": pipe.edge_track.mode}
        i += 1
    if len(out) < len(want):
        raise FileNotFoundError(f"{CLIP}/original.mp4: labelled frames missing")
    return out


def summary(res: dict[int, dict], labels: dict) -> tuple[dict, dict]:
    """Counts per split, and per-frame results. trusted_wrong: the pipeline drives on it (mode pass / grace)
    with the filter's centre wrong."""
    per, tot = {}, {}
    for name, lab in labels["frames"].items():
        r = res[int(name)]
        s, sf = score(r["raw"], lab), score(r["filt"], lab)
        tw = r["mode"] in ("pass", "grace") and sf["kind"] in ("wrong", "false")
        per[name] = {"kind": s["kind"], "err": s["err"], "mode": r["mode"], "trusted_wrong": tw}
        t = tot.setdefault(lab["split"], {"visible": 0, "ok": 0, "wrong": 0, "miss": 0, "hidden": 0, "false": 0,
                                          "right": 0, "trusted_wrong": 0, "errs": []})
        t["hidden" if lab["hidden"] else "visible"] += 1
        t[s["kind"]] += 1
        t["trusted_wrong"] += tw
        t["errs"] += list(s["err"].values())
    return tot, per


def sheets(labels: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cap, want, got, i = cv2.VideoCapture(str(CLIP / "original.mp4")), {int(k) for k in labels["frames"]}, {}, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i in want:
            got[i] = f
        i += 1
    tiles = []
    for name, lab in labels["frames"].items():
        im = cv2.resize(got[int(name)][215:360], None, fx=2, fy=2)
        if lab["centre"]:
            p = np.array([(2 * x, 2 * (y - 215)) for x, y in lab["centre"]], np.int32)
            cv2.polylines(im, [p], False, (0, 255, 255), 1)
            for q in p:
                cv2.circle(im, tuple(int(v) for v in q), 4, (0, 255, 0), 1)
        cv2.putText(im, f"{name} {lab['split'][:3]}{' hidden' if lab['hidden'] else ''}", (5, 25), 0, 0.8, (255, 255, 0), 2)
        tiles.append(im)
    while len(tiles) % 2:
        tiles.append(np.zeros_like(tiles[0]))
    for s in range(0, len(tiles), 14):
        t = tiles[s:s + 14]
        cv2.imwrite(str(OUT / f"sheet_{s // 14}.png"), np.vstack([np.hstack(t[k:k + 2]) for k in range(0, len(t), 2)]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--bundle", action="store_true")
    ap.add_argument("--eval", nargs="+", type=Path, default=[])
    ap.add_argument("--light", default="")
    ap.add_argument("--frames", action="store_true", help="with --eval: list every frame that is not ok / right")
    a = ap.parse_args()
    labels = build()
    if a.bundle:
        n = int(cv2.VideoCapture(str(CLIP / "original.mp4")).get(cv2.CAP_PROP_FRAME_COUNT))
        with open(CLIP / "debug.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["frame", "time"])
            w.writerows([i, f"{i / FPS:.3f}"] for i in range(n))
    if a.sheet:
        sheets(labels)
    if not a.eval:
        OUT.mkdir(parents=True, exist_ok=True)
        LABELS.write_text(json.dumps(labels, indent=1), encoding="utf-8")
        print(f"wrote {LABELS}: {len(labels['frames'])} frames")
        return
    print(f"{'config':>10} {'light':>6} {'split':>11}  wrong/visible  miss  false/hidden  trusted-wrong  err median / p90 (lane widths)")
    for light in ["", *[v for v in a.light.split(",") if v]]:
        for cfg in a.eval:
            tot, per = summary(run(cfg, light), labels)
            nm = cfg.stem.replace("tuned_real_comp_crawl_", "")
            for split, t in sorted(tot.items()):
                e = np.array(t["errs"] or [np.nan])
                print(f"{nm:>10} {light or 'as is':>6} {split:>11}  {t['wrong']:>5}/{t['visible']:<7}  {t['miss']:>4}  "
                      f"{t['false']:>5}/{t['hidden']:<6}  {t['trusted_wrong']:>13}  {np.median(e):.3f} / {np.percentile(e, 90):.2f}",
                      flush=True)
            if a.frames:
                for k, p in per.items():
                    if p["kind"] not in ("ok", "right") or p["trusted_wrong"]:
                        print(f"    {k} {labels['frames'][k]['split'][:4]} {p['kind']:>5} {p['mode']:>5}"
                              f"{' TRUSTED-WRONG' if p['trusted_wrong'] else ''} "
                              + " ".join(f"{y}:{v:.2f}" for y, v in p["err"].items()))


if __name__ == "__main__":
    main()
