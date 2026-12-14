"""S14y9: car files for the sensitivity runs: car_real_pink.yaml with ONE thing 20 % off.
PYTHONPATH=. python races/s14y9/sens_cars.py -> races/s14y9/sens/car_{lockv,angle}_{80,120}.yaml
lockv: steady speed at full lock x k (lock_speed_loss: v_lock = (1 - loss) v, so loss' = 1 - k (1 - loss); straight-line speed
unchanged). angle: full-lock wheel angle x k, both sides. Ranges move with the nominal value."""
from pathlib import Path
import yaml

src = yaml.safe_load(Path("app/sim/config/car_real_pink.yaml").read_text(encoding="utf-8"))
out = Path("races/s14y9/sens"); out.mkdir(exist_ok=True)


def mapped(v, f):
    if not isinstance(v, dict):
        return round(f(v), 4)
    return {"nominal": round(f(v["nominal"]), 4), "range": sorted(round(f(x), 4) for x in v["range"])}


for k in (0.8, 1.2):
    a = dict(src, lock_speed_loss=mapped(src["lock_speed_loss"], lambda x: 1 - k * (1 - x)))
    b = dict(src, **{n: mapped(src[n], lambda x: k * x) for n in ("max_steer_deg", "max_steer_right_deg", "max_steer_left_deg")})
    for n, d in (("lockv", a), ("angle", b)):
        p = out / f"car_{n}_{round(100 * k)}.yaml"
        p.write_text(f"# S14y9 sensitivity: car_real_pink.yaml, {n} x {k} (sens_cars.py)\n" + yaml.safe_dump(d, sort_keys=False), encoding="utf-8")
        print(p, {x: d[x] for x in ("lock_speed_loss", "max_steer_right_deg", "max_steer_left_deg")})
