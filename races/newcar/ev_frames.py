"""S14y12: replay a lap through a profile and tile chosen frames with the detector's result. Live command / mode in the caption.
PYTHONPATH=. python races/newcar/ev_frames.py LAP_DIR PROFILE OUT.jpg frame [frame ...]"""
import csv, sys, cv2, numpy as np
from app.telemetry.overlay import draw_overlay
from app.tools.pink_block import make_pipe
b, prof, out, fr = sys.argv[1], sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4:]]
D, T = (list(csv.DictReader(open(f"{b}/{n}.csv"))) for n in ("debug", "telemetry"))
p = make_pipe(prof)[0]; c = cv2.VideoCapture(b + "/original.mp4"); tiles = []; same = 0
for i, r in enumerate(D[:max(fr) + 1]):
    ok, im = c.read()
    if not ok: break
    res = p.step(im, float(r["time"])); same += (abs(res.cmd.wheel - float(T[i]["wheel"])) < 5)
    if i in fr:
        o = draw_overlay(im, res.state, res.cmd.wheel, res.cmd.speed, (p.detector.cfg.proc_w, p.detector.cfg.proc_h), p.detector.cfg.scan_top * p.detector.cfg.proc_h, info={"det": res.det})
        o = cv2.resize(o, (480, 270)); cv2.rectangle(o, (0, 240), (480, 270), (0, 0, 0), -1)
        cv2.putText(o, f"f{i} live wheel {float(T[i]['wheel']):.0f} {r['et_mode']} turn {r['et_turn'][:4]}", (5, 262), 0, .62, (0, 255, 255), 2); tiles.append(o)
print(f"replay = live wheel (within 5) in {same}/{i+1} frames")
while len(tiles) % 4: tiles.append(np.zeros_like(tiles[0]))
cv2.imwrite(out, cv2.vconcat([cv2.hconcat(tiles[k:k + 4]) for k in range(0, len(tiles), 4)]))
