"""Trace a hand-drawn track's centre line from a phone photo into a sim track file (S14e).

    python -m app.tools.trace_track races/1000398482.jpg --out app/sim/tracks/x_friend.csv
    python -m app.tools.trace_track races/s14q4_phone_a.mp4 --board home --out app/sim/tracks/x_home.csv
    python -m app.tools.trace_track races/boards/pink_track_top_1.jpg --board pink --out app/sim/tracks/x_pink.csv

`--board pink` (S14y8): the lecturer's pink board, 100 x 70 cm measured, so the four board corners give the
scale (no lane width assumed). World frame = the board: (0, 0) = its bottom-left corner, x right, y up.
Driving direction B (clockwise), start on the long left side. Besides the centre the edge lines are traced
as drawn, and each dash (`<out>_lines.csv`): the lanes are mostly 5-7 cm wide and not the same on both
sides, and an offset of the centre line would fold over itself at the tight corners. CSV columns: x_m, y_m, lane_w_m (mean of the two
sides), left_w_m, right_w_m (centre to the nearest point of that edge line).

`--board home` (S14r): the home board, black marker on white foam board, from a phone video frame
(`--t`, s) seen almost from above: the four board corners map to a rectangle of `--aspect` (height /
width; the road then reads equally wide across and along the board), the dark ink is found against a
local background, and the books lying / standing on the board (weights) and the car are masked out
(the chain bridges the dashes under them).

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
# S14r: races/s14q4_phone_a.mp4 frame 30 (t 1.0 s), 1080x1920: board corners TL, TR, BR, BL (px, read off
# zoomed crops) and the masked regions: the standing book (top-left), the C++ book (bottom-middle), the
# "#1" written on the board, the car (left straight)
HOME_CORNERS = ((74, 216), (907, 92), (1036, 1397), (70, 1426))
HOME_MASKS = (((226, 160), (560, 106), (645, 135), (645, 180), (622, 370), (296, 420)),
              ((270, 926), (650, 1000), (680, 1040), (596, 1292), (250, 1180)),
              ((840, 540), (950, 540), (950, 680), (840, 680)),
              ((85, 950), (170, 950), (170, 1070), (85, 1070)))
HOME_T, HOME_ASPECT = 1.0, 1.4
HOME_START = (96, 744)      # the pencil start line across the left straight (px): sample 0 of x_home

# S14y8: races/boards/pink_track_top_1.jpg (3060x4080): board corners TL, TR, BR, BL (px, read off zoomed crops)
PINK_CORNERS = ((623.7, 889.3), (2126.3, 742.3), (2123.7, 3230.0), (405.7, 3093.0))
PINK_SIZE_M = (0.70, 1.00)                      # width, height (user, 2026-12-13)
PINK_PPM = 2000                                 # flattened photo, px per m
PINK_CAR = (58, 1495, 160, 170)                 # the parked car in the flattened photo (x, y, w, h px): masked ...
PINK_HIDDEN = ((168, 1538, 168, 1575), (171, 1640, 171, 1665))    # ... and the dashes beside it, drawn back
PINK_START_M = 0.25                             # start line on the left straight, this far from the bottom edge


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


def homography_corners(corners, aspect: float, width_px: int = 1000) -> tuple[np.ndarray, tuple[int, int]]:
    """Board corners (TL, TR, BR, BL) -> a width_px x aspect*width_px rectangle (+20 px margin)."""
    import cv2
    w, h = width_px, int(round(width_px * aspect))
    dst = np.float32([(20, 20), (20 + w, 20), (20 + w, 20 + h), (20, 20 + h)])
    return cv2.getPerspectiveTransform(np.float32(corners), dst), (w + 40, h + 40)


def ink_dark(img, masks=(), board=None, contrast: int = 45):
    """Black marker on a white board: (dash centroids, solid-line mask), like `ink`. Ink = darker than
    the local background (51 px median) by `contrast`, only inside the `board` polygon (px, None = the
    whole image); `masks` (polygons, px) are cleared first."""
    import cv2
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = ((cv2.medianBlur(g, 51).astype(int) - g) > contrast).astype(np.uint8)
    if board is not None:
        keep = np.zeros_like(m)
        cv2.fillPoly(keep, [np.int32(board)], 1)
        m &= cv2.erode(keep, np.ones((15, 15), np.uint8))     # not the board's own edge / shadow
    for poly in masks:
        cv2.fillPoly(m, [np.int32(poly)], 0)
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, 8)
    dash = np.array([cen[i] for i in range(1, n) if 60 < st[i, 4] < 1500 and max(st[i, 2], st[i, 3]) < 80])
    solid = np.isin(lab, [i for i in range(1, n) if st[i, 4] >= 1500]).astype(np.uint8)
    return dash, solid


def read_image(path: Path, t: float | None = None):
    """A photo, or one frame (at t s) of a video."""
    import cv2
    if path.suffix.lower() in (".mp4", ".mov", ".avi"):
        cap = cv2.VideoCapture(str(path))
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round((t or 0.0) * cap.get(cv2.CAP_PROP_FPS))))
        ok, img = cap.read()
        return img if ok else None
    return cv2.imread(str(path))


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
          ds: float = 0.01, plot: Path | None = None, board: str = "friend", t: float | None = None,
          aspect: float = HOME_ASPECT) -> dict:
    """`board` 'friend' (blue marker, `edges` + `stretch`) or 'home' (S14r: black marker, HOME_CORNERS +
    `aspect`, HOME_MASKS, a video frame at `t`, default HOME_T)."""
    import cv2
    img = read_image(photo, HOME_T if (board == "home" and t is None) else t)
    if img is None:
        raise SystemExit(f"cannot read {photo}")
    if board == "home":
        dash, solid = ink_dark(img, HOME_MASKS, HOME_CORNERS)
        H, size = homography_corners(HOME_CORNERS, aspect)
    else:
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
    if board == "home":                       # edge lines hidden under a book: the median width there
        mk = np.zeros(img.shape[:2], np.uint8)
        for poly in HOME_MASKS:
            cv2.fillPoly(mk, [np.int32(poly)], 255)
        hidden = cv2.dilate(cv2.warpPerspective(mk, H, size), np.ones((61, 61), np.uint8))[xi[:, 1], xi[:, 0]] > 0
        lw[hidden] = np.median(lw[~hidden])
    k = int(round(0.05 / ds))                # 10 cm running mean (periodic)
    lw = np.convolve(np.r_[lw[-k:], lw, lw[:k]], np.ones(2 * k + 1) / (2 * k + 1), "valid")
    lw = np.clip(lw, 0.045, 0.075)
    xy = np.c_[c[:, 0], -c[:, 1]] / ppm       # y up
    origin = xy.mean(0)                       # board px / ppm (y up) of the CSV's (0, 0)
    xy -= origin
    area = 0.5 * np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1])
    if area < 0:                              # counter-clockwise like the other tracks
        xy, lw = xy[::-1].copy(), lw[::-1].copy()
    if board == "home":                       # S14r: start at the board's start line
        p0 = _tf(H, np.array([HOME_START], float))[0]
        q = np.c_[c[:, 0], -c[:, 1]] / ppm
        st = np.array([p0[0], -p0[1]]) / ppm - q.mean(0)
        k0 = int(np.argmin(np.hypot(*(xy - st).T)))
        xy, lw = np.roll(xy, -k0, 0), np.roll(lw, -k0)
    if plot is not None:
        w = cv2.warpPerspective(img, H, size)
        cv2.polylines(w, [c.astype(np.int32)], True, (255, 0, 255), 3)
        for p in pd[seq]:
            cv2.circle(w, tuple(int(v) for v in p), 6, (0, 200, 0), -1)
        cv2.imwrite(str(plot), cv2.resize(w, None, fx=0.45, fy=0.45))
    return {"origin": origin, "xy": xy, "lane_w": lw, "px_per_m": ppm, "dashes": len(dash), "chained": len(seq),
            "line_px": thick}


def _loop(p: np.ndarray, ds: float, sigma: float) -> np.ndarray:
    """Closed line resampled to whole steps of ~ds, smoothed by `sigma` (same units)."""
    from app.maps.track_map import resample_closed
    return resample_closed(smooth_loop(p, ds / 4, sigma), ds)


def trace_pink(photo: Path, sigma_m: float = 0.01, ds: float = 0.01, plot: Path | None = None) -> dict:
    """The pink board (module doc): {'xy', 'left_w', 'right_w', 'spans' (dashes), 'outer', 'inner', 'dashes', 'chained'}, m."""
    import cv2
    img = read_image(photo)
    if img is None:
        raise SystemExit(f"cannot read {photo}")
    k = PINK_PPM
    W, Hh = (int(round(v * k)) for v in PINK_SIZE_M)
    H = cv2.getPerspectiveTransform(np.float32(PINK_CORNERS), np.float32([(0, 0), (W, 0), (W, Hh), (0, Hh)]))
    flat = cv2.warpPerspective(img, H, (W, Hh))
    g = cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY)
    ink = ((cv2.medianBlur(g, 101).astype(int) - g) > 45).astype(np.uint8)
    x, y, w, h = PINK_CAR
    ink[y:y + h, x:x + w] = 0
    for x0, y0, x1, y1 in PINK_HIDDEN:
        cv2.line(ink, (x0, y0), (x1, y1), 1, 7)
    # the road = the blank area between the two edge lines (its outline = outer line, largest hole = inner line)
    shut = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    _, lab = cv2.connectedComponents(1 - shut, connectivity=4)
    road = (lab == lab[1000, 100]).astype(np.uint8)
    cs, hier = cv2.findContours(road, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    out_i = max((i for i in range(len(cs)) if hier[0][i][3] < 0), key=lambda i: cv2.contourArea(cs[i]))
    holes = sorted((c for i, c in enumerate(cs) if hier[0][i][3] == out_i), key=cv2.contourArea)
    region = np.zeros_like(ink)
    cv2.drawContours(region, [cs[out_i]], -1, 1, -1)
    cv2.drawContours(region, [holes[-1]], -1, 0, -1)
    area_hole = cv2.contourArea(holes[-1])
    if not 0.05 < area_hole / (W * Hh) < 0.6:
        raise SystemExit("edge lines not closed: road not found")
    n, dl, st, cen = cv2.connectedComponentsWithStats(ink & cv2.erode(region, np.ones((9, 9), np.uint8)), connectivity=8)
    ends, mids = [], []
    for i in range(1, n):                      # a dash = its two ends and its middle
        if st[i, 4] < 100 or max(st[i, 2], st[i, 3]) > 120 or max(st[i, 2], st[i, 3]) < 18:
            continue
        q = np.argwhere(dl == i)[:, ::-1].astype(float)
        m = q.mean(0)
        ax = np.linalg.svd(q - m, full_matrices=False)[2][0]
        u = (q - m) @ ax
        ends.append((q[u <= np.percentile(u, 3)].mean(0), q[u >= np.percentile(u, 97)].mean(0)))
        mids.append(m)
    mids = np.array(mids)
    seq = chain(mids)
    c = mids[seq]
    if np.sum(c[:, 0] * np.roll(c[:, 1], -1) - np.roll(c[:, 0], -1) * c[:, 1]) < 0:   # y down: > 0 = clockwise = B
        seq = seq[::-1]
    up = lambda p: np.c_[np.asarray(p)[:, 0], Hh - np.asarray(p)[:, 1]] / k        # px -> board metres, y up
    pts, spans = [], []
    for j, i in enumerate(seq):
        a, b = ends[i]
        d = mids[seq[(j + 1) % len(seq)]] - mids[seq[j - 1]]
        if (b - a) @ d < 0:
            a, b = b, a
        pts += [a, mids[i], b]
        spans.append(up([a, mids[i], b]))
    xy = _loop(up(pts), ds, sigma_m)
    left = np.flatnonzero(xy[:, 0] < 0.15)
    xy = np.roll(xy, -int(left[np.argmin(np.abs(xy[left, 1] - PINK_START_M))]), 0)
    t = 0.5 * 0.0035                           # the road outline is the lines' inner border: half a line further out
    def edge(c, sgn):
        p = _loop(up(c[:, 0].astype(float)), 0.005, 0.004)
        d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        nrm = np.c_[d[:, 1], -d[:, 0]] / np.hypot(*d.T)[:, None]
        area = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
        return p + sgn * np.sign(area) * t * nrm
    outer, inner = edge(cs[out_i], 1), edge(holes[-1], -1)
    near = lambda line: np.hypot(*(xy[:, None] - line[None]).transpose(2, 0, 1)).min(1)
    r = {"xy": xy, "left_w": near(outer), "right_w": near(inner), "spans": spans, "outer": outer, "inner": inner,
         "dashes": len(mids), "chained": len(seq)}
    if plot is not None:
        px = lambda p: np.int32(np.c_[p[:, 0] * k, Hh - p[:, 1] * k])
        cv2.polylines(flat, [px(outer)], True, (0, 255, 255), 2)
        cv2.polylines(flat, [px(inner)], True, (0, 255, 255), 2)
        for p in spans:
            cv2.polylines(flat, [px(p)], False, (255, 255, 0), 3)
        for i, p in enumerate(px(xy)):
            cv2.circle(flat, tuple(int(v) for v in p), 5, (0, 200, 0), -1)
            if i % 20 == 0:
                cv2.putText(flat, f"{i * ds:.1f}", tuple(int(v) + 8 for v in p), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 0), 2)
        cv2.imwrite(str(plot), cv2.resize(flat, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))
    return r


def _write_pink(r: dict, photo: Path, out: Path, sigma_m: float) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    mean_w = (r["left_w"] + r["right_w"]) / 2
    out.write_text(f"# {photo.name} traced by app.tools.trace_track --board pink (S14y8): board 100 x 70 cm, direction B, "
                   f"{r['chained']}/{r['dashes']} dashes chained, smoothing {sigma_m} m\n"
                   "x_m,y_m,lane_w_m,left_w_m,right_w_m\n"
                   + "".join(f"{x:.4f},{y:.4f},{m:.4f},{a:.4f},{b:.4f}\n" for (x, y), m, a, b in
                             zip(r["xy"], mean_w, r["left_w"], r["right_w"])), encoding="utf-8")
    out.with_name(out.stem + "_lines.csv").write_text(
        "# drawn lines of " + out.name + ": 0 = outer edge (left of travel), 1 = inner edge, both closed; 2.. = dashes\nline,x_m,y_m\n"
        + "".join(f"{i},{x:.4f},{y:.4f}\n" for i, l in enumerate((r["outer"], r["inner"], *r["spans"])) for x, y in l), encoding="utf-8")
    print(f"wrote {out}: {len(r['xy'])} samples, chained {r['chained']}/{r['dashes']}, left lane "
          f"{np.median(r['left_w']):.3f} [{r['left_w'].min():.3f}, {r['left_w'].max():.3f}], right lane "
          f"{np.median(r['right_w']):.3f} [{r['right_w'].min():.3f}, {r['right_w'].max():.3f}] m")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("photo", type=Path)
    ap.add_argument("--out", type=Path, default=Path("app/sim/tracks/x_friend.csv"))
    ap.add_argument("--stretch", type=float, default=0.95)
    ap.add_argument("--lane-m", type=float, default=0.05)
    ap.add_argument("--sigma-m", type=float, help="centre smoothing (m); default 0.02, pink 0.01")
    ap.add_argument("--plot", type=Path)
    ap.add_argument("--board", choices=("friend", "home", "pink"), default="friend")
    ap.add_argument("--t", type=float, help="video frame time (s); home default HOME_T")
    ap.add_argument("--aspect", type=float, default=HOME_ASPECT, help="home: board height / width")
    a = ap.parse_args(argv)
    if a.board == "pink":
        a.sigma_m = a.sigma_m or 0.01
        _write_pink(trace_pink(a.photo, a.sigma_m, plot=a.plot), a.photo, a.out, a.sigma_m)
        return
    a.sigma_m = a.sigma_m or 0.02
    r = trace(a.photo, stretch=a.stretch, lane_m=a.lane_m, sigma_m=a.sigma_m, plot=a.plot, board=a.board, t=a.t,
              aspect=a.aspect)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    head = (f"# {a.photo.name} traced by app.tools.trace_track (S14e): {r['chained']}/{r['dashes']} dashes chained, "
            f"{r['px_per_m']:.0f} px/m from lane {a.lane_m} m, "
            + (f"board home t {a.t if a.t is not None else HOME_T} s aspect {a.aspect}" if a.board == "home"
               else f"stretch {a.stretch}")
            + f", smoothing {a.sigma_m} m\n"
            "x_m,y_m,lane_w_m\n")
    rows = "".join(f"{x:.4f},{y:.4f},{w:.4f}\n" for (x, y), w in zip(r["xy"], r["lane_w"]))
    a.out.write_text(head + rows, encoding="utf-8")
    print(f"wrote {a.out}: {len(r['xy'])} samples = {len(r['xy']) * 0.01:.2f} m, chained {r['chained']}/{r['dashes']}, "
          f"lane {np.median(r['lane_w']):.3f} m [{r['lane_w'].min():.3f}, {r['lane_w'].max():.3f}]")


if __name__ == "__main__":
    main()
