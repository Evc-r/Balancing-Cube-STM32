from dataclasses import replace
from math import hypot, nan, sqrt

import pytest

from attitude import Tracker, angles, calibrate
from imu import Sample


BIAS = (-2.24, -0.68, 0.53)
UP = (0, 0, 1)
ZERO = (0, 0, 0)
ROLL_30 = (0, 0.5, sqrt(3) / 2)


def reading(i, accel=UP, gyro=ZERO):
    return Sample(i, i * 100, 0x68, accel, gyro)


def stationary():
    samples = []
    for i in range(50):
        sign = (-1) ** i
        samples.append(reading(i, (0, 0, 1.008 + sign * 0.004),
                               (-2.24 + sign * 0.16, -0.68, 0.53)))
    return samples


def test_bias_removed_on_all_axes():
    bias = calibrate(stationary())
    assert bias == pytest.approx(BIAS)
    tracker = Tracker(bias)
    for i in range(150):
        q = tracker.update(reading(i, gyro=BIAS))
    assert q == pytest.approx((1, 0, 0, 0))


@pytest.mark.parametrize("change", [
    dict(seq=30), dict(ms=3000), dict(address=0x69),
    dict(gyro_dps=(nan, 0, 0)), dict(gyro_dps=(0, 0, 20)),
    dict(accel_g=(0, 0, 1.5)), dict(accel_g=ROLL_30),
])
def test_reject_bad_calibration_sample(change):
    samples = stationary()
    samples[25] = replace(samples[25], **change)
    with pytest.raises(ValueError):
        calibrate(samples)


def test_reject_inadequate_calibration_windows():
    samples = stationary()
    for window in (
        samples[:-1],
        [replace(s, ms=75 * s.seq) for s in samples],
        [replace(s, accel_g=UP) for s in samples],
        [replace(s, gyro_dps=BIAS) for s in samples],
        [replace(s, gyro_dps=(0, 0, 9 + 0.1 * (-1) ** s.seq)) for s in samples],
        [replace(s, gyro_dps=(0, 0, (-1) ** s.seq)) for s in samples],
        [replace(s, accel_g=(0, 0.03 * (-1) ** s.seq, 1)) for s in samples],
    ):
        with pytest.raises(ValueError):
            calibrate(window)


@pytest.mark.parametrize("accel,expected", [
    (ROLL_30, (30, 0, 0)),
    ((-0.5, 0, sqrt(3) / 2), (0, 30, 0)),
    ((0, 0, -1), (180, 0, 0)),
])
def test_seed_tilt(accel, expected):
    q = Tracker(ZERO).update(reading(0, accel))
    assert angles(q) == pytest.approx(expected)


def test_body_to_world_yaw_and_counter_wrap():
    tracker = Tracker(ZERO)
    for i in range(11):
        q = tracker.update(Sample((i - 5) % 2**32, (i * 100 - 550) % 2**32,
                                  0x68, UP, (0, 0, 90)))
    assert q == pytest.approx((sqrt(0.5), 0, 0, sqrt(0.5)))
    assert angles(q) == pytest.approx((0, 0, 90))


def test_zero_yaw_preserves_tilt():
    tracker = Tracker(ZERO)
    for i in range(11):
        q = tracker.update(reading(i, ROLL_30, (0, 45, 45 * sqrt(3))))
    assert angles(q) == pytest.approx((30, 0, 90))
    assert angles(tracker.zero_yaw()) == pytest.approx((30, 0, 0))
    assert angles(tracker.update(reading(11, ROLL_30))) == pytest.approx((30, 0, 0))


def test_gyro_during_linear_acceleration_then_gravity_feedback():
    tracker = Tracker(ZERO)
    tracker.update(reading(0))
    q = tracker.update(reading(1, (1, 0, 1), (90, 0, 0)))
    assert angles(q) == pytest.approx((9, 0, 0))
    for i in range(2, 52):
        q = tracker.update(reading(i, ROLL_30))
    assert hypot(*q) == pytest.approx(1)
    assert angles(q) == pytest.approx((30, 0, 0), abs=0.1)


@pytest.mark.parametrize("change", [dict(seq=3), dict(ms=100), dict(ms=3000),
                                    dict(gyro_dps=(0, 0, nan))])
def test_discontinuity_requires_fresh_tilt(change):
    tracker = Tracker(ZERO)
    tracker.update(reading(0))
    tracker.update(reading(1, gyro=(0, 0, 90)))
    with pytest.raises(ValueError):
        tracker.update(replace(reading(2), **change))
    assert angles(tracker.update(reading(9, ROLL_30))) == pytest.approx((30, 0, 0))
