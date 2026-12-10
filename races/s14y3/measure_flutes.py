"""S14y3: flute pitch / amplitude on the full-res photos. Flutes run the long way of the board
(horizontal in pink_top / pink_desk), so the profile is taken down the rows of a centre crop."""
import cv2, numpy as np
out = []
def p(s): print(s); out.append(s)
for name, box, board_px in [("pink_top", (1400, 1150, 2200, 1750), 2800), ("pink_desk", (1300, 1100, 2400, 1700), 3300)]:
    im = cv2.imread(f"races/boards/{name}.jpg")
    x0, y0, x1, y1 = box
    hsv = cv2.cvtColor(im[y0:y1, x0:x1], cv2.COLOR_BGR2HSV).astype(float)
    for ch, nm in [(2, "V"), (1, "S")]:
        for axis, lab in [(1, "down rows"), (0, "across cols")]:
            prof = hsv[..., ch].mean(axis=axis)
            hp = prof - cv2.GaussianBlur(prof.reshape(-1, 1), (0, 0), 20).ravel()
            F = np.abs(np.fft.rfft(hp * np.hanning(len(hp))))
            k = int(np.argmax(F[8:len(F)//2])) + 8
            p(f"{name} {nm} {lab}: high-pass std {hp.std():.2f}, p2-p98 {np.ptp(np.percentile(hp,[2,98])):.2f}, "
              f"dominant period {len(hp)/k:.1f} px  (board long side ~{board_px} px -> {len(hp)/k/board_px*1000:.1f} mm if 1 m)")
    # single-pixel-column texture (not averaged): local std of V
    v = hsv[..., 2]
    p(f"{name} raw V local std (5x5) median {np.median(cv2.blur(v*v,(5,5))-cv2.blur(v,(5,5))**2)**0.5:.2f}")
open("races/s14y3/flute_numbers.txt", "w").write("\n".join(out) + "\n")
