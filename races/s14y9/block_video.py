"""S14y9 car block: phone top view beside the overlay, one clock (player time = log time).
Wheel / speed / mode / lateral error are the LIVE log; only the drawn lines are a replay (marked where its mode differs from the live one).
PYTHONPATH=. python races/s14y9/block_video.py PHONE.mp4 LAP_DIR PROFILE OFF ROT180(0/1) OUT.mp4   (phone time = log time + OFF)"""
import csv, sys
import cv2, numpy as np
from app.pipeline import Pipeline
from app.telemetry.overlay import draw_overlay
from app.tools.pink_sim import config_path
from app.web.server import controller_cfgs

V, LAP, PROF, OFF, ROT, OUT = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5] == "1", sys.argv[6]
D = list(csv.DictReader(open(LAP + "/debug.csv"))); T = list(csv.DictReader(open(LAP + "/telemetry.csv")))
t = np.array([float(r["time"]) for r in D]); wh = np.array([float(r["wheel"]) for r in T])[:len(t)]; sp = np.array([float(r["speed"]) for r in T])[:len(t)]
COL = {"pass": (90, 200, 90), "hold": (0, 165, 255), "stop": (60, 60, 255), "grace": (0, 230, 230), "track": (90, 200, 90)}
FPS, F = 15, cv2.FONT_HERSHEY_SIMPLEX
cap, ph = cv2.VideoCapture(LAP + "/original.mp4"), cv2.VideoCapture(V); pf = ph.get(5); pi, pim = -1, np.zeros((960, 540, 3), np.uint8)
pipe = Pipeline(**controller_cfgs(config_path(PROF), "pd"))
out = cv2.VideoWriter(OUT, cv2.CAP_MSMF, cv2.VideoWriter_fourcc(*"H264"), FPS, (1820, 960)); enc = "H264"
if not out.isOpened():
    out = cv2.VideoWriter(OUT, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (1820, 960)); enc = "mp4v"
put = lambda im, s, x, y, k=1.0, c=(255, 255, 255), w=2: cv2.putText(im, s, (x, y), F, k, c, w, cv2.LINE_AA)
n = 0
for i, r in enumerate(D[:len(wh)]):
    ok, im = cap.read()
    if not ok:
        break
    st = pipe.step(im, t[i])
    if t[i] < n / FPS and i + 1 < len(wh):
        continue
    dc = pipe.detector.cfg
    ov = draw_overlay(im, st.state, wh[i], sp[i], (dc.proc_w, dc.proc_h), dc.scan_top * dc.proc_h)
    if ov.shape[:2] != (720, 1280):
        ov = cv2.resize(ov, (1280, 720))
    want = round((t[i] + OFF) * pf)
    while pi < want:
        g = ph.grab(); pi += 1
        if not g:
            break
        if pi == want:
            f = cv2.resize(ph.retrieve()[1], (540, 960), interpolation=cv2.INTER_AREA); pim = cv2.rotate(f, cv2.ROTATE_180) if ROT else f
    m = r["et_mode"] or "-"; turn = float(r["et_turn"] or 0); c = COL.get(m, (200, 200, 200))
    cv = np.full((960, 1820, 3), 25, np.uint8); cv[:, :540] = pim; cv[:720, 540:] = ov
    cv2.rectangle(cv, (541, 1), (1818, 718), c, 5)
    put(cv, f"{t[i]:5.1f} s", 560, 775, 1.5, (255, 255, 255), 3); put(cv, m.upper() + (" RIGHT" if turn > 0 and m == "hold" else " LEFT" if turn < 0 and m == "hold" else ""), 560, 830, 1.2, c, 3)
    put(cv, f"lat {float(r['lateral_err'] or 0):+.2f}", 560, 880, .9); put(cv, PROF, 560, 930, .8, (170, 170, 170))
    if pipe.edge_track.mode != m:
        put(cv, "lines differ from live", 1440, 700, .9, (60, 60, 255))
    # live wheel (white) and speed (orange), -4 .. +2 s
    x0, x1, y0, y1 = 960, 1800, 750, 940; X = lambda q: x0 + (q - t[i] + 4) / 6 * (x1 - x0)
    k = (t > t[i] - 4) & (t < t[i] + 2)
    cv2.line(cv, (x0, (y0 + y1) // 2), (x1, (y0 + y1) // 2), (90, 90, 90), 1); cv2.rectangle(cv, (x0, y0), (x1, y1), (90, 90, 90), 1)
    for a, cc, sc in ((sp, (0, 140, 255), 100), (wh, (255, 255, 255), 100)):
        cv2.polylines(cv, [np.c_[X(t[k]), y1 - a[k] / sc * (y1 - y0)].astype(np.int32)], False, cc, 2, cv2.LINE_AA)
    cv2.line(cv, (int(X(t[i])), y0), (int(X(t[i])), y1), (0, 255, 255), 2)
    put(cv, "wheel", 880, 770, .6, (255, 255, 255), 1); put(cv, "R 100", 890, 800, .5, (170, 170, 170), 1); put(cv, "50", 915, 850, .5, (170, 170, 170), 1); put(cv, "L 0", 905, 940, .5, (170, 170, 170), 1); put(cv, "speed", 880, 905, .6, (0, 140, 255), 1)
    while n / FPS <= t[i]:
        out.write(cv); n += 1
out.release(); print(OUT, enc, "frames", n, "seconds %.1f" % (n / FPS), "log %.1f" % t[-1])
