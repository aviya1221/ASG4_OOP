"""Phone stills at rec times (phone t = rec t - 14), plus a contact sheet. Usage: phone_stills.py t1 t2 ..."""
import sys
import cv2
import numpy as np
cap = cv2.VideoCapture("races/20261208_233949.mp4")
fps = cap.get(cv2.CAP_PROP_FPS)
print("fps", fps, "frames", cap.get(cv2.CAP_PROP_FRAME_COUNT), "size", cap.get(3), cap.get(4))
tiles = []
for t in map(float, sys.argv[1:]):
    cap.set(cv2.CAP_PROP_POS_FRAMES, int((t - 14) * fps))
    ok, f = cap.read()
    if not ok:
        continue
    f = cv2.resize(f, (640, int(640 * f.shape[0] / f.shape[1])))
    cv2.putText(f, f"rec {t}", (10, 30), 0, 1, (0, 0, 255), 2)
    tiles.append(f)
    cv2.imwrite(f"races/s14o/phone/rec_{t}.jpg", f)
rows = [np.hstack(tiles[i:i + 3] + [np.zeros_like(tiles[0])] * (3 - len(tiles[i:i + 3]))) for i in range(0, len(tiles), 3)]
cv2.imwrite("races/s14o/phone/sheet.jpg", np.vstack(rows))
