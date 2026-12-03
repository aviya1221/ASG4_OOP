"""Trace a hand-drawn track's centre line from a phone photo into a sim track file (S14e).

    python -m app.tools.trace_track races/1000398482.jpg --out app/sim/tracks/x_friend.csv

The photo shows the whole board slightly from the side. Steps:
1. ink mask (blue marker by default) closed by 7 px, then split into dashes (small blobs: the
   dashed centre line) and solid lines (the edge lines);
2. perspective: the two long board edges converge at a vanishing point V1; the homography that
   sends the line through V1 (along the board's short edge) to infinity makes them parallel, an
   affine step makes the board edges perpendicular; the remaining stretch along the board is the
   one that makes the measured road width the same in every direction (`--stretch`);
3. the dashes are chained along the loop by heading (predictive nearest neighbour), resampled
   and smoothed with a periodic Gaussian (`--sigma-m`, removes dash jitter, keeps the bends);
4. scale: the median lane width (centre line to edge-line centre) = `--lane-m` (S13b: road ~10 cm,
   so 0.05 m); the lane width along the loop is measured too (distance to the nearest edge line),
   smoothed over 10 cm and clipped to [0.045, 0.075] m (road 9-15 cm).
Output CSV: x_m, y_m, lane_w_m every 1 cm, counter-clockwise, y up. Use `--plot` to check the trace.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

# photo 1000398482.jpg (x_friend): board edges read off the board mask (px): left edge (232, 0) ->
# (78, 960), right edge (1106, 160) -> (955, 1440), short edge (828, 0) -> (1106, 112)
FRIEND_EDGES = ((232, 0, 78, 960), (1106, 160, 955, 1440), (828, 0, 1106, 112))


def _line(x0, y0, x1, y1):
    return np.cross([x0, y0, 1.0], [x1, y1, 1.0])


def _tf(H, p):
    q = np.c_[p, np.ones(len(p))] @ H.T
    return q[:, :2] / q[:, 2:]


def homography(edges, stretch: float, shape) -> tuple[np.ndarray, tuple[int, int]]:
    left, right, short = edges
    v1 = np.cross(_line(*left), _line(*right))
    d = np.array([short[2] - short[0], short[3] - short[1], 0.0])
    linf = np.cross(v1, v1 + d * v1[2])
    linf = linf / linf[2]
    P = np.array([[1, 0, 0], [0, 1, 0], linf])
    side = _tf(P, np.array([left[:2], left[2:]], float))
    top = _tf(P, np.array([short[:2], short[2:]], float))
    sd, td = side[1] - side[0], top[1] - top[0]
    B = np.linalg.inv(np.c_[td / np.linalg.norm(td), sd / np.linalg.norm(sd)])
    A = np.eye(3)
    A[:2, :2] = np.diag([1.0, stretch]) @ B
    H = A @ P
    h, w = shape[:2]
    c = _tf(H, np.array([[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1]], float))
    lo = c.min(0) - 20
    H = np.array([[1, 0, -lo[0]], [0, 1, -lo[1]], [0, 0, 1]]) @ H
    return H, tuple(int(v) for v in np.ceil(c.max(0) - lo + 20))


def ink(img, hue=(95, 130)):
    """(dash centroids (n, 2), solid-line mask) from the marker ink."""
    import cv2
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] > hue[0]) & (hsv[..., 0] < hue[1]) & (hsv[..., 1] > 70) & (hsv[..., 2] > 60)).astype(np.uint8)
    # close small breaks so edge lines in shadow stay one blob instead of dash-like pieces
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    dash = np.array([cen[i] for i in range(1, n) if 5 < st[i, 4] < 400 and max(st[i, 2], st[i, 3]) < 60])
    solid = np.isin(lab, [i for i in range(1, n) if st[i, 4] >= 400]).astype(np.uint8)
    return dash, solid


def chain(pts: np.ndarray) -> list[int]:
    """Order the dashes along the loop: next = nearest dash ahead (heading-weighted)."""
    n = len(pts)
    used = np.zeros(n, bool)
    i = int(np.argmin(pts[:, 1]))
    seq, used[i] = [i], True
    dnn = np.sort(np.hypot(*(pts[:, None] - pts[None]).transpose(2, 0, 1)), 1)[:, 1]
    sp = float(np.median(dnn))
    v = None
    while True:
        p = pts[seq[-1]]
        dd = np.hypot(*(pts - p).T)
        dd[used] = np.inf
        if v is None:
            j = int(np.argmin(dd))
        else:
            cosang = ((pts - p) / (dd[:, None] + 1e-9)) @ v
            score = np.where((dd < 4.5 * sp) & (cosang > 0.55), dd * (1 + 3 * (1 - cosang)), np.inf)
            j = int(np.argmin(score))
            if not np.isfinite(score[j]):     # a gap (photo crop, faint dashes): one wider look
                score = np.where((dd < 9 * sp) & (cosang > 0.2), dd * (1 + 3 * (1 - cosang)), np.inf)
                j = int(np.argmin(score))
            if not np.isfinite(score[j]):
                break
        w = pts[j] - p
        w /= np.linalg.norm(w)
        v = w if v is None else (v + w) / np.linalg.norm(v + w)
        seq.append(j)
        used[j] = True
    return seq


def smooth_loop(p: np.ndarray, step: float, sigma: float) -> np.ndarray:
    q = np.vstack([p, p[:1]])
    cum = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]
    su = np.arange(0, cum[-1], step)
    r = np.c_[np.interp(su, cum, q[:, 0]), np.interp(su, cum, q[:, 1])]
    k = int(4 * sigma / step)
    g = np.exp(-0.5 * (np.arange(-k, k + 1) * step / sigma) ** 2)
    g /= g.sum()
    rr = np.vstack([r[-k:], r, r[:k]])
    return np.c_[np.convolve(rr[:, 0], g, "valid"), np.convolve(rr[:, 1], g, "valid")]


def trace(photo: Path, edges=FRIEND_EDGES, stretch: float = 0.95, lane_m: float = 0.05, sigma_m: float = 0.02,
          ds: float = 0.01, plot: Path | None = None) -> dict:
    import cv2
    img = cv2.imread(str(photo))
    if img is None:
        raise SystemExit(f"cannot read {photo}")
    dash, solid = ink(img)
    H, size = homography(edges, stretch, img.shape)
    pd = _tf(H, dash)
    seq = chain(pd)
    sm = cv2.warpPerspective(solid * 255, H, size, flags=cv2.INTER_NEAREST)
    free = cv2.distanceTransform((sm == 0).astype(np.uint8), cv2.DIST_L2, 5)
    thick = 2 * float(np.percentile(cv2.distanceTransform((sm > 0).astype(np.uint8), cv2.DIST_L2, 5)[sm > 0], 90))
    # first pass in px to get the scale, then resample every ds metres
    c_px = smooth_loop(pd[seq], 2.0, 12.0)
    xi = np.clip(c_px.round().astype(int), 0, np.array(size) - 1)
    lane_px = free[xi[:, 1], xi[:, 0]] + thick / 2
    ppm = float(np.median(lane_px)) / lane_m
    c = smooth_loop(pd[seq], ds * ppm, sigma_m * ppm)
    xi = np.clip(c.round().astype(int), 0, np.array(size) - 1)
    lw = (free[xi[:, 1], xi[:, 0]] + thick / 2) / ppm
    k = int(round(0.05 / ds))                 # 10 cm running mean (periodic)
    lw = np.convolve(np.r_[lw[-k:], lw, lw[:k]], np.ones(2 * k + 1) / (2 * k + 1), "valid")
    lw = np.clip(lw, 0.045, 0.075)
    xy = np.c_[c[:, 0], -c[:, 1]] / ppm       # y up
    xy -= xy.mean(0)
    area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
    if area < 0:                              # counter-clockwise like the other tracks
        xy, lw = xy[::-1].copy(), lw[::-1].copy()
    if plot is not None:
        w = cv2.warpPerspective(img, H, size)
        cv2.polylines(w, [c.astype(np.int32)], True, (255, 0, 255), 3)
        for p in pd[seq]:
            cv2.circle(w, tuple(int(v) for v in p), 6, (0, 200, 0), -1)
        cv2.imwrite(str(plot), cv2.resize(w, None, fx=0.45, fy=0.45))
    return {"xy": xy, "lane_w": lw, "px_per_m": ppm, "dashes": len(dash), "chained": len(seq),
            "line_px": thick}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("photo", type=Path)
    ap.add_argument("--out", type=Path, default=Path("app/sim/tracks/x_friend.csv"))
    ap.add_argument("--stretch", type=float, default=0.95)
    ap.add_argument("--lane-m", type=float, default=0.05)
    ap.add_argument("--sigma-m", type=float, default=0.02)
    ap.add_argument("--plot", type=Path)
    a = ap.parse_args(argv)
    r = trace(a.photo, stretch=a.stretch, lane_m=a.lane_m, sigma_m=a.sigma_m, plot=a.plot)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    head = (f"# {a.photo.name} traced by app.tools.trace_track (S14e): {r['chained']}/{r['dashes']} dashes chained, "
            f"{r['px_per_m']:.0f} px/m from lane {a.lane_m} m, stretch {a.stretch}, smoothing {a.sigma_m} m\n"
            "x_m,y_m,lane_w_m\n")
    rows = "".join(f"{x:.4f},{y:.4f},{w:.4f}\n" for (x, y), w in zip(r["xy"], r["lane_w"]))
    a.out.write_text(head + rows, encoding="utf-8")
    print(f"wrote {a.out}: {len(r['xy'])} samples = {len(r['xy']) * 0.01:.2f} m, chained {r['chained']}/{r['dashes']}, "
          f"lane {np.median(r['lane_w']):.3f} m [{r['lane_w'].min():.3f}, {r['lane_w'].max():.3f}]")


if __name__ == "__main__":
    main()
