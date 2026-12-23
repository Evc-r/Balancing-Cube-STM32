from io import BytesIO

import pytest

from imu import capture, check_stationary


class Stream(BytesIO):
    timeout = 1.0

    def reset_input_buffer(self):
        self.seek(0)

    def read_until(self, expected=b"\n", size=None):
        return self.readline(min(23, size))


def frame(seq=1, ms=100, axes="0,0,16384,-131,0,0", addr=104):
    return f"CUBE1,S,{seq},{ms},{addr},234,1,0,1,1,{axes}\r\n".encode()


def test_full_stationary_window():
    data = b"".join(frame(i, i * 100, f"{i},16384,0,0,0,{-i}") for i in range(20))
    samples = capture(Stream(data))
    check_stationary(samples)
    assert len(samples) == 20
    assert samples[-1].ms == 1900
    assert samples[-1].accel_g[1] == 1.0


def test_rollover_and_fragmented_capture():
    data = b"3,4,5\n" + frame(4294967295, 4294967200, addr=105)
    data += frame(0, 4, "1,2,16382,0,0,0", addr=105)
    samples = capture(Stream(data), count=2)
    check_stationary(samples)
    assert samples[0].address == 105
    assert samples[0].accel_g == (0, 0, 1)
    assert samples[0].gyro_dps == (-1, 0, 0)
    assert samples[1].seq == 0


@pytest.mark.parametrize(("data", "message"), [
    (b"CUBE1,E,NO_DEVICE,0,0\n", "0x68 or 0x69"),
    (b"CUBE1,S,short\n", "Malformed"),
    (b"CUBE1,S," + b"1" * 160, "oversize"),
    (frame().replace(b"234", b"235"), "WHO_AM_I"),
    (frame().replace(b"234,1,0", b"234,65,0"), "power"),
    (frame().replace(b"234,1,0,1,1", b"234,1,0,1,7"), "config"),
    (frame(addr=106), "address"),
    (frame(axes="1,2,3,4,5,-32769"), "int16"),
    (frame().replace(b"16384", b"1e4"), "Malformed"),
    (frame() + frame(1, 200), "sequence"),
    (frame() + frame(2, 99), "interval"),
    (frame() + frame(2, 200, addr=105), "address"),
    (frame() + b"junk\n", "Malformed"),
], ids=["fault", "short", "oversize", "identity", "power", "config", "address",
        "overflow", "nondecimal", "duplicate", "time", "changed_address", "junk"])
def test_bad_stream(data, message):
    with pytest.raises(AssertionError, match=message):
        capture(Stream(data), count=2)


@pytest.mark.parametrize("data", [b"", b"unrelated firmware\n", frame()[:-2]])
def test_missing_firmware_or_truncation(data):
    with pytest.raises(AssertionError, match="Timed out"):
        capture(Stream(data), timeout=0.02)


@pytest.mark.parametrize(("axes", "message"), [
    ("0,0,16384,-131,0,0", "stuck"),
    ("0,0,0,1,2,3", "acceleration"),
    ("0,0,16384,1100,1100,1100", "gyro"),
])
def test_bad_measurement(axes, message):
    samples = capture(Stream(frame() + frame(2, 200, axes)), count=2)
    with pytest.raises(AssertionError, match=message):
        check_stationary(samples)
