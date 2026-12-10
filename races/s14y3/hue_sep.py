"""S14y3 Q4: can hue (+ S) separate the pink board from the grey tile floor? Real photo pixels.
python races/s14y3/hue_sep.py -> races/s14y3/hue_sep.txt"""
import cv2, numpy as np
out = []
def p(s): print(s); out.append(s)
def circ(a, b): d = np.abs(a.astype(int) - b) % 180; return np.minimum(d, 180 - d)
for name, board, floor in [("pink_top", (1100, 1000, 3200, 2400), [(50, 1200, 550, 2000), (3500, 1800, 4000, 2500)]),
                           ("pink_desk", (800, 900, 3200, 2200), [(1000, 2650, 2400, 3000)])]:
    im = cv2.imread(f"races/boards/{name}.jpg")
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    x0, y0, x1, y1 = board
    b = hsv[y0:y1, x0:x1].reshape(-1, 3)
    f = np.concatenate([hsv[a:c, xx:z].reshape(-1, 3) for xx, a, z, c in floor])
    a = b[:, 0].astype(float) * np.pi / 90
    hb = int(round(np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 2)) % 180
    sb = np.median(b[:, 1])
    p(f"{name}: board median H {hb} S {sb:.0f} V {np.median(b[:,2]):.0f}; floor H p50 {np.median(f[:,0]):.0f} "
      f"S {np.median(f[:,1]):.0f} V {np.median(f[:,2]):.0f}  (floor V / board V {np.median(f[:,2])/np.median(b[:,2]):.2f})")
    for D in (6, 8, 10, 12, 15):
        for smin in (0, 30):
            inb = (circ(b[:, 0], hb) <= D) & (b[:, 1] >= smin)
            inf = (circ(f[:, 0], hb) <= D) & (f[:, 1] >= smin)
            p(f"   paper = hue within {D:2d} of board hue, S >= {smin:2d}: board kept {inb.mean():.4f}, floor taken {inf.mean():.4f}")
open("races/s14y3/hue_sep.txt", "w").write("\n".join(out) + "\n")
