"""S14y13: the new own car (2026-12-16) as a sim car profile on the pink board (real_pink_new); the old car stays as it was."""
import numpy as np
import pytest

from app.sim.track_gen import BOARD_CAR
from app.sim.vehicle import CarParams, Vehicle, car_yaml_path
from app.training.benchmark import CONTROLLER_CAR, noise_path


def circle_cm(car: CarParams, wheel: float) -> float:
    """Radius of the car's middle at a steady wheel, 16 %."""
    v = Vehicle(car)
    v.command(0.0, wheel, 16.0)
    pts = []
    for i in range(2500):
        v.step(0.01)
        if i > 300:
            pts.append(v.point(car.wheelbase_m / 2))
    p = np.array(pts)
    c = (p.max(0) + p.min(0)) / 2
    return 100 * np.hypot(*(p - c).T).mean()


def test_new_car_circles_match_the_phone_video():
    """Measured from above: left (wheel 0) ~16.2 cm, right (wheel 100) ~11.0 cm."""
    car = CarParams.from_yaml(car_yaml_path("real_pink_new"))
    assert circle_cm(car, 0.0) == pytest.approx(16.2, abs=0.4)
    assert circle_cm(car, 100.0) == pytest.approx(11.0, abs=0.4)


def test_new_car_differs_from_the_old_one_only_in_steering():
    old = CarParams.from_yaml(car_yaml_path("real_pink"))
    new = CarParams.from_yaml(car_yaml_path("real_pink_new"))
    assert (old.max_steer_left_deg, old.max_steer_right_deg) == (19.8, 20.3)
    for k, a in vars(old).items():
        if "steer" not in k or k == "steer_deadzone":
            assert vars(new)[k] == a, k


def test_old_car_stays_the_board_default():
    assert BOARD_CAR["x_pink"] == "real_pink"
    assert CONTROLLER_CAR["real_pink_new"] == CONTROLLER_CAR["real_pink"] == "real"
    assert noise_path("real_pink_new") == noise_path("real_pink")
