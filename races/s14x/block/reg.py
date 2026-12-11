"""S14x block: phone path for 175635 with an anchor frame of this video (the books moved since the reference)."""
import sys
from pathlib import Path
import cv2, numpy as np
from app.sim import track_gen
from app.tools import trace_track as T
from app.tools.board_screen import TRACK

CUR = ((1414, 177), (1446, 1024), (166, 1002), (256, 174))   # ref TL, TR, BR, BL in the anchor (phone t 20)
trace = T.trace(Path("races/s14q4_phone_a.mp4"), board="home")
ppm, origin = trace["px_per_m"], trace["origin"]
Hb, _ = T.homography_corners(CUR, T.HOME_ASPECT)
track = track_gen.get_track(TRACK)

def to_img(xy):
    bp = np.column_stack([(xy[:, 0] + origin[0]) * ppm, -(xy[:, 1] + origin[1]) * ppm])
    return T._tf(np.linalg.inv(Hb), bp)

if __name__ == "__main__":
    anchor = cv2.imread("races/s14x/block/anchor.png")
    pts = np.asarray(track.xy)
    v = anchor.copy()
    for P, col in ((pts, (0, 0, 255)), (track.left_edge, (0, 200, 0)), (track.right_edge, (255, 0, 0))):
        cv2.polylines(v, [to_img(np.asarray(P)).astype(np.int32)], True, col, 2)
    cv2.imwrite("races/s14x/block/overlay_anchor.jpg", cv2.resize(v, (960, 540)))


def path(video, anchor, Hb, rotate="", board_poly=None):
    """(n, 3) phone t, x, y: each frame ORB-registered to `anchor` (same session), then Hb to the board."""
    orb = cv2.ORB_create(4000)
    mask = np.zeros(anchor.shape[:2], np.uint8)
    cv2.fillPoly(mask, [np.int32(board_poly)], 255)
    kr, dr = orb.detectAndCompute(cv2.cvtColor(anchor, cv2.COLOR_BGR2GRAY), mask)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING)
    cap = cv2.VideoCapture(str(video))
    fps, rows, i = cap.get(cv2.CAP_PROP_FPS), [], -1
    while True:
        ok, f = cap.read()
        if not ok:
            break
        i += 1
        if rotate:
            f = cv2.rotate(f, cv2.ROTATE_90_CLOCKWISE if rotate == "cw" else cv2.ROTATE_90_COUNTERCLOCKWISE)
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        yellow = ((hsv[..., 0] > 15) & (hsv[..., 0] < 35) & (hsv[..., 1] > 110) & (hsv[..., 2] > 120)).astype(np.uint8)
        n, _, st, cen = cv2.connectedComponentsWithStats(yellow, 8)
        if n < 2:
            continue
        j = 1 + int(np.argmax(st[1:, 4]))
        if not 80 <= st[j, 4] <= 6000:
            continue
        k, d = orb.detectAndCompute(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None)
        if d is None:
            continue
        good = [a for a, b in (p for p in bf.knnMatch(d, dr, k=2) if len(p) == 2) if a.distance < 0.75 * b.distance]
        if len(good) < 30:
            continue
        H, inl = cv2.findHomography(np.float32([k[a.queryIdx].pt for a in good]),
                                    np.float32([kr[a.trainIdx].pt for a in good]), cv2.RANSAC, 3.0)
        if H is None or inl.sum() < 25:
            continue
        p = T._tf(Hb @ H, cen[j][None])[0] / ppm
        rows.append((i / fps, p[0] - origin[0], -p[1] - origin[1]))
    return np.array(rows)


def analyse(video, anchor, Hb, offset, out, rotate="", board_poly=None):
    from app.tools.board_screen import SpotWidth, table
    widths, rows, t_prev = SpotWidth(track), [], None
    for t, x, y in path(video, anchor, Hb, rotate, board_poly):
        _, s, lat = track.project(np.array([x, y]))
        if abs(lat) > 0.12:
            continue
        if t_prev is not None and t - t_prev > 1.5:
            widths.spot, widths.buf = "", []
        t_prev = t
        widths.add(s, lat, t)
        rows.append((t - offset, s, lat, x, y))
    np.savetxt(out, rows, delimiter=",", fmt="%.4f", header="rec_t,s_m,lat_m,x_m,y_m", comments="")
    print(f"== {video}: {len(rows)} car positions\n{table(widths.passes, widths.inward, widths.secs)}")
