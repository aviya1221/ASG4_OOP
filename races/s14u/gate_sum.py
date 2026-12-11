"""S14u gate table: python races/s14u/gate_sum.py s14x lr235 ...  (reads gate_<name>_seed{0,3,6}.txt)
Per config: micro exits per seed block (without x_friend), exits on oval / chicane / hairpin, x_friend, laps."""
import sys
from pathlib import Path

D = Path(__file__).parent
for name in sys.argv[1:]:
    micro, x, laps, key = [], [], 0, {"m_oval": 0, "m_chicane": 0, "m_hairpin": 0}
    for s in (0, 3, 6):
        f = D / f"gate_{name}_seed{s}.txt"
        if not f.exists():
            micro.append("-")
            continue
        m = xf = 0
        for line in f.read_text().splitlines():
            p = line.split()
            if len(p) >= 6 and p[0] == "full" and p[1].startswith(("m_", "x_")):
                ex, lp = int(p[3]), int(p[4])
                laps += lp
                if p[1] == "x_friend":
                    xf += ex
                else:
                    m += ex
                    if p[1] in key:
                        key[p[1]] += ex
        micro.append(m)
        x.append(xf)
    tot = sum(v for v in micro if v != "-")
    print(f"{name:>8}: micro {' + '.join(map(str, micro))} = {tot} | oval/chicane/hairpin "
          f"{key['m_oval']}/{key['m_chicane']}/{key['m_hairpin']} | x_friend {' + '.join(map(str, x))} = {sum(x)} "
          f"| laps {laps}")
