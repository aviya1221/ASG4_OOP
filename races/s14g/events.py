"""S14g: every frame that could end a fallback or vote (filter + detector tier 0, conf >= 0.3, tracker turn set),
with the tracker's mode before it, e_far / lat (lane widths), side vs turn. Base config (reach off).
python races/s14g/events.py RUN CFG OUT.csv"""
import csv, sys
from pathlib import Path
import cv2
sys.path.insert(0, '.')
from app.pipeline import Pipeline
from app.web.server import controller_cfgs
from app.tools.replay_race import load_debug, race_start
run, cfg, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
rows = {int(r['frame']): r for r in load_debug(run)}
start = race_start(rows)
pipe = Pipeline(**controller_cfgs(cfg, 'pd'))
et = pipe.edge_track
ev = {}
orig = et._step
def spy(det, state, t, width):
    ev.clear()
    if state is not None and state.fallback_tier == 0 and state.confidence >= 0.3 and det.state is not None \
            and det.state.fallback_tier == 0 and width > 0:
        ef = (state.center_x(et.dc.far_row) - et.dc.cam_x) / max(width * et._far_scale(), 1.0)
        ev.update(mode0=et.mode, turn0=et.turn, ef=round(ef, 3), lat=round(state.lateral_err, 3),
                  conf=round(state.confidence, 3), trusted=int(et._trusted(det, state)))
    return orig(det, state, t, width)
et._step = spy
cap = cv2.VideoCapture(str(run / 'original.mp4')); i = -1; res = []
while True:
    ok, fr = cap.read(); i += 1
    if not ok: break
    r = rows.get(i)
    if r is None or i < start: continue
    st = pipe.step(fr, float(r['time']))
    if ev and ev['turn0'] != 0:
        res.append(dict(frame=i, **ev, mode1=et.mode, turn1=et.turn, flipped=int(et.flipped), wheel=round(st.cmd.wheel)))
with open(out, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
print(out, len(res))
