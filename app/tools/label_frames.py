"""Hand-label lane ground truth on the frames extracted by inspect_video (S1).

Usage:
    python -m app.tools.label_frames [--redo FILE ...]

For every frame in data/frames/index.csv, and at each of the fixed rows (blue
guide lines), click the CENTRE OF THE PAINTED LINE on the LEFT of the lane the
car is driving in, then the centre of the line on its RIGHT. Lane centre =
midpoint and lane width = distance, both measured at that row. The grey margin
lets you click a line that has just left the image when its position is obvious.

Keys:
    x      no label for the current row (a line is not visible / not sure)
    u      undo the last click
    r      restart this frame
    b      mark the whole frame unusable (car off track, no lane in view)
    SPACE  save the frame and go to the next (all rows must be clicked or skipped)
    q      save and quit; run again to resume where you stopped

Labels are stored in proc pixels (640x360, the detector's working size) in
data/frames/labels.json, which is committed. Frames already labelled are
skipped unless named with --redo.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

FRAMES = Path("data/frames")
LABELS = FRAMES / "labels.json"
PROC_W, PROC_H = 640, 360
ROWS = [335, 290, 245]  # proc rows: near, mid, far (ROI top is ~185)
SCALE = 2               # display = 2x proc
MARGIN = 160            # grey margin each side, display px
ZOOM_SRC, ZOOM = 40, 5  # magnifier: 40x40 full-res px shown 5x

WIN = "label lanes (x skip row, u undo, r restart, b unusable, SPACE next, q quit)"


def load_labels() -> dict:
    if LABELS.exists():
        return json.loads(LABELS.read_text(encoding="utf-8"))
    return {
        "proc_size": [PROC_W, PROC_H],
        "rows": ROWS,
        "convention": "x of the centre of the painted line left/right of the ego lane, proc px; "
                      "null row = not labelled; frame unusable = true means no ground truth",
        "frames": {},
    }


def save_labels(labels: dict) -> None:
    LABELS.write_text(json.dumps(labels, indent=1), encoding="utf-8")


class Labeller:
    def __init__(self, full: np.ndarray, meta: dict):
        self.full = full
        self.meta = meta
        disp = cv2.resize(full, (PROC_W * SCALE, PROC_H * SCALE), interpolation=cv2.INTER_AREA)
        self.base = cv2.copyMakeBorder(disp, 0, 0, MARGIN, MARGIN, cv2.BORDER_CONSTANT,
                                       value=(90, 90, 90))
        self.fx = full.shape[1] / PROC_W
        self.fy = full.shape[0] / PROC_H
        self.clicks: list[float | None] = []  # flat: row0 L, row0 R, row1 L, ... (None = skipped)
        self.mouse = (0, 0)

    @property
    def done(self) -> bool:
        return len(self.clicks) >= 2 * len(ROWS)

    def on_mouse(self, event, x, y, *_):
        self.mouse = (x, y)
        if event == cv2.EVENT_LBUTTONDOWN and not self.done:
            self.clicks.append((x - MARGIN) / SCALE)

    def skip_row(self):
        if self.done:
            return
        if len(self.clicks) % 2 == 1:
            self.clicks.pop()
        self.clicks += [None, None]

    def result(self) -> dict:
        rows = {}
        for i, y in enumerate(ROWS):
            left, right = self.clicks[2 * i], self.clicks[2 * i + 1]
            if left is None or right is None:
                rows[str(y)] = None
            else:
                left, right = sorted((left, right))
                rows[str(y)] = {"left": round(left, 1), "right": round(right, 1)}
        return rows

    def render(self) -> np.ndarray:
        img = self.base.copy()
        cur = len(self.clicks)
        for i, y in enumerate(ROWS):
            yd = y * SCALE
            active = cur // 2 == i and not self.done
            cv2.line(img, (0, yd), (img.shape[1], yd), (255, 200, 0) if active else (160, 90, 0),
                     2 if active else 1)
            pts = self.clicks[2 * i: 2 * i + 2]
            for x in pts:
                if x is not None:
                    xd = int(round(x * SCALE + MARGIN))
                    cv2.line(img, (xd, yd - 14), (xd, yd + 14), (0, 0, 255), 2)
            if len(pts) == 2 and None not in pts:
                c = int(round((pts[0] + pts[1]) / 2 * SCALE + MARGIN))
                cv2.circle(img, (c, yd), 6, (0, 255, 255), -1)
        if not self.done:
            side = "LEFT" if cur % 2 == 0 else "RIGHT"
            msg = f"row {cur // 2 + 1}/{len(ROWS)} (y={ROWS[cur // 2]}): click {side} line centre"
        else:
            msg = "all rows done: SPACE to save, u to undo"
        head = f"{self.meta['file']}  [{self.meta['split']}, {self.meta['category']}]"
        for k, t in enumerate((head, msg)):
            cv2.putText(img, t, (MARGIN + 10, 30 + 30 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (0, 0, 0), 4)
            cv2.putText(img, t, (MARGIN + 10, 30 + 30 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                        (0, 255, 255), 2)
        self.draw_zoom(img)
        return img

    def draw_zoom(self, img: np.ndarray) -> None:
        """Magnifier from the full-resolution frame around the cursor."""
        mx, my = self.mouse
        cx = int(((mx - MARGIN) / SCALE) * self.fx)
        cy = int((my / SCALE) * self.fy)
        h, w = self.full.shape[:2]
        half = ZOOM_SRC // 2
        pad = cv2.copyMakeBorder(self.full, half, half, half, half, cv2.BORDER_CONSTANT,
                                 value=(90, 90, 90))
        cx = int(np.clip(cx, 0, w - 1))
        cy = int(np.clip(cy, 0, h - 1))
        x0, y0 = cx + half - half, cy + half - half
        if x0 < 0 or x0 + ZOOM_SRC > pad.shape[1]:
            return
        crop = pad[y0:y0 + ZOOM_SRC, x0:x0 + ZOOM_SRC]
        big = cv2.resize(crop, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_NEAREST)
        s = big.shape[0]
        cv2.line(big, (s // 2, 0), (s // 2, s), (0, 255, 0), 1)
        cv2.line(big, (0, s // 2), (s, s // 2), (0, 255, 0), 1)
        ox = 0 if mx > img.shape[1] // 2 else img.shape[1] - s
        img[img.shape[0] - s:, ox:ox + s] = big


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--redo", nargs="*", default=[], help="frame files to label again")
    args = ap.parse_args()

    labels = load_labels()
    with open(FRAMES / "index.csv", newline="", encoding="utf-8") as f:
        index = list(csv.DictReader(f))
    todo = [m for m in index if m["file"] not in labels["frames"] or m["file"] in args.redo]
    print(f"{len(todo)} frames to label ({len(index) - len(todo)} already done)")

    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    for n, meta in enumerate(todo, 1):
        full = cv2.imread(str(FRAMES / meta["file"]))
        if full is None:
            print(f"missing {meta['file']}, skipped")
            continue
        lab = Labeller(full, meta)
        cv2.setMouseCallback(WIN, lab.on_mouse)
        print(f"[{n}/{len(todo)}] {meta['file']}")
        while True:
            cv2.imshow(WIN, lab.render())
            key = cv2.waitKey(20) & 0xFF
            if key == ord("q"):
                save_labels(labels)
                print(f"saved {len(labels['frames'])} frames to {LABELS}")
                cv2.destroyAllWindows()
                return
            if key == ord("x"):
                lab.skip_row()
            elif key == ord("u") and lab.clicks:
                lab.clicks.pop()
            elif key == ord("r"):
                lab.clicks.clear()
            elif key == ord("b"):
                labels["frames"][meta["file"]] = {"split": meta["split"], "unusable": True, "rows": {}}
                break
            elif key == ord(" ") and lab.done:
                labels["frames"][meta["file"]] = {"split": meta["split"], "unusable": False,
                                                  "rows": lab.result()}
                break
            if cv2.getWindowProperty(WIN, cv2.WND_PROP_VISIBLE) < 1:
                save_labels(labels)
                print("window closed; progress saved")
                return
        save_labels(labels)
    cv2.destroyAllWindows()
    print(f"done: {len(labels['frames'])} frames in {LABELS}")


if __name__ == "__main__":
    main()
