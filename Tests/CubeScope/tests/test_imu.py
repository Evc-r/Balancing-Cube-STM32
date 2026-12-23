from math import hypot
from statistics import mean

from imu import capture, check_stationary


def test_icm20948_stationary(board):
    print("Keep the cube stationary while collecting ICM-20948 samples.")
    samples = capture(board)
    address = samples[0].address
    if address == 0x69:
        print("WARNING: AD0 reads high (0x69). The V1.02 PCB expects 0x68. Check R28.")
    print(f"ICM-20948 at 0x{address:02X}, WHO_AM_I 0xEA, {len(samples)} fresh samples")
    print(f"Mean acceleration {mean(hypot(*s.accel_g) for s in samples):.3f} g, "
          f"peak gyro {max(hypot(*s.gyro_dps) for s in samples):.2f} deg/s")
    check_stationary(samples)
