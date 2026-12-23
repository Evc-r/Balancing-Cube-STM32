"""Six-axis sensor fusion with a fixed rotation from cube to sensor axes."""

from math import asin, atan2, cos, degrees, dist, hypot, isfinite, radians, sin, sqrt
from statistics import fmean

from imu import Sample


Vector = tuple[float, float, float]
Quaternion = tuple[float, float, float, float]
IDENTITY = (1.0, 0.0, 0.0, 0.0)
# The PCB's printed +X points along (-1, 1, 0) in cube coordinates.
EDGE_TWIST = -150.0


def _interval(previous: Sample | None, sample: Sample) -> int:
    if not all(isfinite(v) for v in (*sample.accel_g, *sample.gyro_dps)):
        raise ValueError("Invalid sensor reading. Check the connection.")
    if previous is None:
        return 0
    ms = (sample.ms - previous.ms) & 0xFFFFFFFF
    if (sample.address != previous.address
            or sample.seq != (previous.seq + 1) & 0xFFFFFFFF
            or not 50 <= ms <= 150):
        raise ValueError("Sensor stream interrupted. Hold still and retry.")
    return ms


def calibrate(samples: list[Sample]) -> Vector:
    """Estimate raw gyro bias in degrees per second while held still at any tilt."""
    if len(samples) < 50:
        raise ValueError("Hold still for at least five seconds.")
    total = 0
    previous = None
    for sample in samples:
        total += _interval(previous, sample)
        previous = sample
    if not 90 <= total / (len(samples) - 1) <= 110:
        raise ValueError("Expected a 10 Hz stream. Check the sample rate.")

    accel = [s.accel_g for s in samples]
    gyro = [s.gyro_dps for s in samples]
    gravity = tuple(map(fmean, zip(*accel)))
    bias = tuple(map(fmean, zip(*gyro)))
    if accel.count(accel[0]) == len(samples) or gyro.count(gyro[0]) == len(samples):
        raise ValueError("Sensor readings are stuck. Check the connection.")
    accel_error = [dist(a, gravity) for a in accel]
    gyro_error = [dist(g, bias) for g in gyro]
    if (not 0.9 <= hypot(*gravity) <= 1.1 or hypot(*bias) > 5
            or max(accel_error) > 0.04 or fmean(e*e for e in accel_error) > 0.016**2
            or max(gyro_error) > 1.25 or fmean(e*e for e in gyro_error) > 0.65**2):
        raise ValueError("Motion detected. Set the sensor down and retry.")
    return bias


def _compose(a: Quaternion, b: Quaternion) -> Quaternion:
    w, x, y, z = a
    r, i, j, k = b
    q = (w*r - x*i - y*j - z*k, w*i + x*r + y*k - z*j,
         w*j - x*k + y*r + z*i, w*k + x*j - y*i + z*r)
    norm = hypot(*q)
    return tuple(v / norm for v in q)


def _up(q: Quaternion) -> Vector:
    """World Z expressed in body axes."""
    w, x, y, z = q
    return 2*(x*z - w*y), 2*(y*z + w*x), 1 - 2*(x*x + y*y)


def corner_mount(twist_deg: float = EDGE_TWIST) -> Quaternion:
    """Cube to IMU rotation. The (+X,+Y,+Z) corner lies along sensor +Z."""
    roll = radians(45) / 2
    pitch = -asin(1 / sqrt(3)) / 2
    twist = radians(twist_deg) / 2
    tilt = _compose((cos(pitch), 0, sin(pitch), 0), (cos(roll), sin(roll), 0, 0))
    return _compose((cos(twist), 0, 0, sin(twist)), tilt)


def angles(q: Quaternion) -> Vector:
    """Return roll, pitch and relative yaw in degrees, using ZYX Euler angles."""
    w, x, y, z = q
    ax, ay, az = _up(q)
    return (degrees(atan2(ay, az)), degrees(asin(max(-1, min(1, -ax)))),
            degrees(atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z))))


def _advance(q: Quaternion, rate: Vector, dt: float) -> Quaternion:
    speed = hypot(*rate)
    if not speed:
        return q
    half = speed * dt / 2
    scale = sin(half) / speed
    return _compose(q, (cos(half), *(v * scale for v in rate)))


class Tracker:
    """Integrate one continuous stream. After an error, the next sample reseeds tilt."""

    def __init__(self, bias_dps: Vector, mount: Quaternion = IDENTITY):
        if len(bias_dps) != 3 or not all(map(isfinite, bias_dps)):
            raise ValueError("Invalid gyro bias. Calibrate again.")
        self.bias_dps = tuple(bias_dps)
        self.mount = mount
        self.q = IDENTITY
        self._last = None

    @property
    def pose(self) -> Quaternion:
        return _compose(self.q, self.mount)

    def update(self, sample: Sample) -> Quaternion:
        try:
            dt = _interval(self._last, sample) / 1000
        except ValueError:
            self._last = None
            self.q = IDENTITY
            raise
        ax, ay, az = sample.accel_g
        g = hypot(ax, ay, az)
        if self._last is None:
            if not 0.85 <= g <= 1.15:
                raise ValueError("Hold the sensor still to establish tilt.")
            roll = atan2(ay, az) / 2
            pitch = atan2(-ax, hypot(ay, az)) / 2
            self.q = _compose((cos(pitch), 0, sin(pitch), 0),
                              (cos(roll), sin(roll), 0, 0))
        else:
            rate = tuple(radians(v - b) for v, b in zip(sample.gyro_dps, self.bias_dps))
            self.q = _advance(self.q, rate, dt)
            if 0.9 <= g <= 1.1:
                x, y, z = _up(self.q)
                # Measured cross predicted up corrects tilt without a heading reference.
                gain = 2.0 / g
                feedback = (gain * (ay*z - az*y), gain * (az*x - ax*z),
                            gain * (ax*y - ay*x))
                self.q = _advance(self.q, feedback, dt)
        self._last = sample
        return self.pose

    def zero_yaw(self) -> Quaternion:
        half = -radians(angles(self.pose)[2]) / 2
        self.q = _compose((cos(half), 0, 0, sin(half)), self.q)
        return self.pose
