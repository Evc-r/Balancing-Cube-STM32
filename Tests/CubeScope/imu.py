"""Read CUBE1 USB records without sending application commands."""

from dataclasses import dataclass
from math import hypot
import re
from time import monotonic


@dataclass(frozen=True)
class Sample:
    seq: int
    ms: int
    address: int
    accel_g: tuple[float, float, float]
    gyro_dps: tuple[float, float, float]


def parse(line: bytes) -> Sample:
    fault = re.fullmatch(rb"CUBE1,E,([A-Z0-9_]+),([0-9]+),(-?[0-9]+)", line)
    if fault:
        stage, addr, detail = fault.groups()
        if stage == b"NO_DEVICE":
            raise AssertionError(
                "Firmware fault NO_DEVICE. No readable device at 0x68 or 0x69. "
                "Check power, ground, PB8 SCL and PB7 SDA. Use --bare for the MCU alone."
            )
        raise AssertionError(
            f"Firmware fault {stage.decode()} at 0x{int(addr):02X}, detail {int(detail)}"
        )
    if not re.fullmatch(rb"CUBE1,S(?:,[0-9]+){8}(?:,-?[0-9]+){6}", line):
        raise AssertionError(f"Malformed CUBE1 record: {line!r}")
    seq, ms, addr, who, pwr1, pwr2, acc, gyro, *raw = map(int, line.split(b",")[2:])
    assert max(seq, ms) <= 0xFFFFFFFF, "Expected uint32 sequence and timestamp"
    assert addr in (0x68, 0x69), f"Unexpected I2C address 0x{addr:02X}"
    assert who == 0xEA, f"WHO_AM_I 0x{who:02X}, expected 0xEA"
    assert (pwr1, pwr2) == (1, 0), f"Unexpected power registers {pwr1}, {pwr2}"
    assert max(acc, gyro) <= 255 and (acc & 0x3F, gyro & 0x3F) == (1, 1), (
        f"Unexpected accel/gyro config {acc}, {gyro}"
    )
    assert all(-32768 <= n <= 32767 for n in raw), "Sensor value outside int16"
    ax, ay, az, gx, gy, gz = raw
    return Sample(seq, ms, addr, (ax / 16384, ay / 16384, az / 16384),
                  (gx / 131, gy / 131, gz / 131))


def capture(board, count=20, timeout=5.0) -> list[Sample]:
    samples = []
    board.reset_input_buffer()
    deadline = monotonic() + timeout
    pending = b""
    original_timeout = board.timeout
    try:
        board.timeout = min(timeout, 0.1)
        while len(samples) < count:
            if monotonic() >= deadline:
                raise AssertionError(
                    f"Timed out waiting for CUBE1 diagnostics ({len(samples)}/{count}). "
                    "Check the firmware and USB connection."
                )
            pending += board.read_until(b"\n", size=161 - len(pending))
            assert len(pending) <= 160, "Received oversize USB record"
            if not pending.endswith(b"\n"):
                continue
            line, pending = pending[:-1].removesuffix(b"\r"), b""
            if not samples and not line.startswith(b"CUBE1,"):
                continue
            sample = parse(line)
            if samples:
                last = samples[-1]
                assert sample.address == last.address, "I2C address changed mid-stream"
                assert sample.seq == (last.seq + 1) & 0xFFFFFFFF, "Skipped or stale sequence"
                dt = (sample.ms - last.ms) & 0xFFFFFFFF
                assert 50 <= dt <= 200, f"Unexpected sample interval {dt} ms"
            samples.append(sample)
        return samples
    finally:
        board.timeout = original_timeout


def check_stationary(samples: list[Sample]):
    for sample in samples:
        g = hypot(*sample.accel_g)
        speed = hypot(*sample.gyro_dps)
        assert 0.8 <= g <= 1.2, f"Sample {sample.seq} acceleration {g:.3f} g outside 0.8 to 1.2 g"
        assert speed <= 10, f"Sample {sample.seq} gyro {speed:.2f} deg/s exceeds 10 deg/s"
    assert len({s.accel_g for s in samples}) > 1, "Accelerometer readings stuck"
    assert len({s.gyro_dps for s in samples}) > 1, "Gyroscope readings stuck"
