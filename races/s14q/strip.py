"""Synced strip: phone frame (board) + live state text, every STEP s. python strip.py OUT RACE OFFSET T0 T1 STEP [PHONE]"""
import sys, cv2, csv, numpy as np
out, rec, off, t0, t1, step = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
ph = cv2.VideoCapture(sys.argv[7] if len(sys.argv) > 7 else "races/s14q3_phone.mp4"); pf = ph.get(5)
ov = cv2.VideoCapture(rec + "/overlay.mp4")
D = list(csv.DictReader(open(rec + "/debug.csv"))); T = list(csv.DictReader(open(rec + "/telemetry.csv")))
tt = np.array([float(d["time"]) for d in D]); ims = []
for rt in np.arange(t0, t1 + 1e-6, step):
    ph.set(1, int((rt + off) * pf)); ok, p = ph.read()
    p = cv2.resize(p, (270, 480)) if ok else np.zeros((480, 270, 3), np.uint8)
    i = int(np.argmin(abs(tt - rt))); ov.set(1, i); ok, o = ov.read()
    o = cv2.resize(o, (270, 152)) if ok else np.zeros((152, 270, 3), np.uint8)
    d = D[i]; f = lambda k: float(d[k]) if d[k] else float("nan")
    tile = np.zeros((480 + 152 + 40, 270, 3), np.uint8); tile[:480] = p; tile[480:632] = o
    cv2.putText(tile, f"rec{rt:.1f} T{d['tier']} c{f('confidence'):.2f}", (3, 650), 0, 0.5, (0, 255, 255), 1)
    cv2.putText(tile, f"lat{f('lateral_err'):+.2f} W{float(T[i]['wheel']):.0f} S{float(T[i]['speed']):.0f}", (3, 668), 0, 0.5, (0, 255, 255), 1)
    ims.append(tile)
ims += [np.zeros_like(ims[0])] * (-len(ims) % 7)
cv2.imwrite(out, np.vstack([np.hstack(ims[k:k + 7]) for k in range(0, len(ims), 7)]))
