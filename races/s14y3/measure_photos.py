"""S14y3: measure the two phone photos of the pink corrugated-plastic board (races/boards/, not committed).
python races/s14y3/measure_photos.py  -> races/s14y3/photo_numbers.txt"""
import cv2, numpy as np

out = []
def p(*a):
    s = " ".join(str(x) for x in a); print(s); out.append(s)

def hsv_stats(name, img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(float)
    h = hsv[:, 0] * 2 * np.pi / 180
    hm = (np.degrees(np.arctan2(np.sin(h).mean(), np.cos(h).mean())) / 2) % 180
    p(f"  {name:<26} H circ-mean {hm:5.1f}  S p10/50/90 {np.percentile(hsv[:,1],[10,50,90]).round(0)}"
      f"  V p10/50/90 {np.percentile(hsv[:,2],[10,50,90]).round(0)}")
    return hm, np.median(hsv[:, 1]), np.median(hsv[:, 2])

top = cv2.imread("races/boards/pink_top.jpg"); desk = cv2.imread("races/boards/pink_desk.jpg")
H, W = top.shape[:2]; f = W / 1000.0          # coordinates below read on the 1000 px wide copy
def R(img, x0, y0, x1, y1): return img[int(y0*f):int(y1*f), int(x0*f):int(x1*f)]

p("== pink_top (top-down, floor, cool light) ==")
p(" board corners (1000 px copy): TL (157,210) TR (843,165) BR (845,645) BL (205,648)")
for nm, r in [("centre", (400, 330, 600, 470)), ("upper (darker)", (300, 230, 700, 290)),
              ("glare band", (420, 380, 620, 450)), ("lower", (300, 560, 700, 620)),
              ("left", (200, 300, 300, 550)), ("right", (720, 300, 820, 550))]:
    hsv_stats(nm, R(top, *r))
p(" floor tiles + grout:")
hsv_stats("floor tile", R(top, 30, 330, 140, 480))
g = cv2.cvtColor(R(top, 0, 0, 1000, 750), cv2.COLOR_BGR2HSV)
p(" label (white, barcode):"); hsv_stats("label", R(top, 812, 168, 840, 205))
# label size vs board width
p(f"  label approx 28 x 37 px on a board 690 x 440 px -> {28/690:.3f} x {37/440:.3f} of the board's width / height")
# glare band: V along the board's short axis (rows), column profile mean
bd = cv2.cvtColor(R(top, 260, 220, 780, 630), cv2.COLOR_BGR2HSV)[..., 2].astype(float)
rowv = bd.mean(axis=1); colv = bd.mean(axis=0)
p(f" V profile across rows (top->bottom, 8 steps): {np.round(rowv[::len(rowv)//8],0)}")
p(f"  max/min row mean V {rowv.max():.0f}/{rowv.min():.0f} = {rowv.max()/rowv.min():.2f}")
p(f" V profile across columns (8 steps): {np.round(colv[::len(colv)//8],0)}  ratio {colv.max()/colv.min():.2f}")
# flutes: high-pass of the profile perpendicular to the flutes; flutes run the long way (horizontal here)
for nm, prof in [("rows (flutes along x?)", rowv), ("cols", colv)]:
    hp = prof - cv2.GaussianBlur(prof.reshape(-1, 1), (0, 0), 15).ravel()
    F = np.abs(np.fft.rfft(hp)); k = np.argmax(F[3:]) + 3
    p(f"  high-pass {nm}: std {hp.std():.2f} V, peak period {len(hp)/k*1000/W*f:.1f} px of 1000 copy"
      f" ({len(hp)/k:.1f} px full res)")
# grout lines
fl = cv2.cvtColor(R(top, 0, 0, 150, 750), cv2.COLOR_BGR2HSV)[..., 2].astype(float)
p(f" floor V p5 (grout) / p50 (tile): {np.percentile(fl,5):.0f} / {np.percentile(fl,50):.0f}")

p("== pink_desk (leaning on desk, warm light) ==")
for nm, r in [("centre", (350, 300, 650, 450)), ("upper", (300, 150, 700, 230)), ("lower", (300, 480, 700, 580)),
              ("left", (60, 200, 200, 500))]:
    hsv_stats(nm, R(desk, *r))
hsv_stats("floor tile", R(desk, 250, 650, 600, 740))
open("races/s14y3/photo_numbers.txt", "w").write("\n".join(out) + "\n")
