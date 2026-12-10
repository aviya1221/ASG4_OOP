"""S14y3: summary of eval_all.csv: per config, scenes that fail (with ink: tier 0 < 1 or err > 0.15;
polarity not dark_on_light), + the colour grid (where blue ink is lost) and label / seam false-ink shares.
python races/s14y3/summ.py -> races/s14y3/summary.txt"""
import csv, collections
from pathlib import Path
D = Path(__file__).parent
r = list(csv.DictReader(open(D / "eval_all.csv")))
cfgs = list(dict.fromkeys(x["config"] for x in r))
scenes = list(dict.fromkeys(x["scene"] for x in r))
by = {(x["scene"], x["config"]): x for x in r}
out = []
def p(s=""): print(s); out.append(s)
bad = lambda x: x["polarity"] != "dark_on_light" or (x["lock"] != "" and (float(x["t0"]) < 1 or float(x["err"]) > 0.15))
p(f"{len(scenes)} scenes x {len(cfgs)} configs")
for c in cfgs:
    f = [s for s in scenes if bad(by[(s, c)])]
    p(f"{c}: {len(f)} failing scenes")
p()
p("== scenes where any config fails (t0 / err, '.' = pass) ==")
for s in scenes:
    if any(bad(by[(s, c)]) for c in cfgs):
        p(f"{s:<34} " + " | ".join((f"{float(by[(s,c)]['t0']):.1f}/{float(by[(s,c)]['err']):.2f}" if bad(by[(s, c)]) else ".").ljust(9) for c in cfgs))
p("   (" + " | ".join(cfgs) + ")")
p()
p("== colour grid, race_default: which board colours lose which ink (t0 < 1) ==")
for ink in ("black", "blue150", "blue122"):
    lost = [s.split()[1] + "/" + s.split()[2] for s in scenes if s.startswith("col ") and s.endswith(ink) and "V" not in s.split()[3] and bad(by[(s, cfgs[0])])]
    p(f"  {ink}: lost on {lost or 'none'}")
p()
p("== blank-board false ink share (max over 3 frames, race_default) for label / seam / edge / flute / glare scenes ==")
for s in scenes:
    x = by[(s, cfgs[0])]
    if float(x["fink"]) > 0 or float(x["false"]) > 0:
        p(f"  {s:<34} false-ink {100*float(x['fink']):.1f} % of band px; blank-board lane {float(x['false']):.2f}")
(D / "summary.txt").write_text("\n".join(out) + "\n")
