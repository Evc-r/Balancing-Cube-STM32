"""Check the viewer's USB framing, profile and 3D axes without opening a port."""
from math import sqrt
from types import SimpleNamespace

import pytest

import sensor_session as ss
from cube_view import blend, matrix
from imu import Sample
from viewer import QApplication, QInputDialog, Viewer
from attitude import angles


@pytest.fixture
def view(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(ss, "PROFILE_DIR", tmp_path)
    window = Viewer()
    window.timer.stop()
    window.stream.port = SimpleNamespace(port="test", close=lambda: None)
    yield window
    window.close()


def test_flat_corner_pcb_points_a_cube_vertex_up(view):
    view.accept(Sample(1, 100, 104, (0, 0, 1), (0, 0, 0)))
    heights = [axis[2] for axis in matrix(view.cube.target)]
    assert heights == pytest.approx([1/sqrt(3)] * 3)
    view.accept(Sample(2, 200, 104, (0, 0, 1), (0, 0, 60)))
    assert view.chart.history[-1] == pytest.approx([60/sqrt(3)] * 3)
    view.zero_yaw()
    assert [axis[2] for axis in matrix(view.cube.target)] == pytest.approx(heights)


@pytest.mark.parametrize("gravity, expected", [
    ((0, 0, 1), "0.0°"),
    ((0, .5, sqrt(3)/2), "30.0°"),
    ((-.5, 0, sqrt(3)/2), "30.0°"),
    ((.5, -.5, sqrt(.5)), "45.0°"),
    ((1, 0, 0), "90.0°"),
    ((0, 0, -1), "180.0°"),
])
def test_balance_angle_is_from_the_designated_corner(view, gravity, expected):
    view.accept(Sample(1, 100, 104, gravity, (0, 0, 0)))
    assert view.balance_value.text() == expected
    view.idle("Disconnected")
    assert view.balance_value.text() == "—"


def test_balance_follows_fused_tilt_and_ignores_heading(view):
    view.accept(Sample(1, 100, 104, (0, 0, 1), (0, 0, 0)))
    # Acceleration outside the gravity gate leaves gyro integration in control.
    view.accept(Sample(2, 200, 104, (0, 0, 1.4), (90, 0, 0)))
    assert view.balance_value.text() == "9.0°"
    view.zero_yaw()
    view.accept(Sample(3, 300, 104, (0, 0, 1.4), (0, 0, 0)))
    assert view.balance_value.text() == "9.0°"


def test_zero_balance_saves_direction_and_reset_restores_corner(view):
    tilted = Sample(1, 100, 104, (0, .5, sqrt(3)/2), (0, 0, 0))
    assert not view.zero_balance_button.isEnabled()
    view.accept(tilted)
    pose = view.cube.target
    view.zero_balance_button.click()
    assert view.balance_value.text() == "0.0°"
    assert view.cube.target == pose
    assert view.tilt_target.direction[2] == pytest.approx(0, abs=1e-10)
    view.zero_yaw()
    assert view.balance_value.text() == "0.0°"
    view.idle("Reconnect")
    assert not view.zero_balance_button.isEnabled()
    view.accept(Sample(1, 100, 104, (0, -.5, sqrt(3)/2), (0, 0, 0)))
    assert view.balance_value.text() == "60.0°"
    view.reset_balance_button.click()
    assert view.balance_value.text() == "30.0°"
    assert not view.reset_balance_button.isEnabled()
    view.idle("Reconnect")
    view.accept(tilted)
    assert view.balance_value.text() == "30.0°"


def test_zero_balance_is_device_specific_and_separate_from_gyro(view):
    ss.Profile(ss.SERIAL, 104, "2026-12-23T20:51:00+00:00", 80, (-2., .5, 0.)).save()
    original = ss.profile_path(104).read_bytes()
    tilted = Sample(1, 100, 104, (.5, 0, sqrt(3)/2), (-2, .5, 0))
    view.accept(tilted)
    view.cal_button.click()
    assert not view.zero_balance_button.isEnabled()
    view.cal_button.click()
    view.zero_balance_button.click()
    view.accept(Sample(1, 100, 105, tilted.accel_g, (0, 0, 0)))
    assert view.balance_value.text() == "30.0°"
    view.accept(tilted)
    assert view.balance_value.text() == "0.0°"
    assert ss.profile_path(104).read_bytes() == original


def test_printed_imu_x_points_along_edge_from_cube_x_toward_y(view):
    view.accept(Sample(1, 100, 104, (0, 0, 1), (60, 0, 0)))
    expected = (-1/sqrt(2), 1/sqrt(2), 0)
    assert [axis[0] for axis in matrix(view.cube.target)] == pytest.approx(expected)
    assert view.chart.history[-1] == pytest.approx(tuple(60*x for x in expected))


def test_mount_twist_persists_and_tilt_tracks_physical_board(view, monkeypatch):
    flat = Sample(1, 100, 104, (0, 0, 1), (0, 0, 0))
    view.accept(flat)
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *args: (90, True))
    view.mount_button.click()
    assert angles(view.cube.target) == pytest.approx((45, -35.26439, 90), abs=.0001)
    view.zero_yaw()
    view.accept(Sample(2, 200, 104, (0, 0, 1), (0, 0, 0)))
    assert angles(view.cube.target) == pytest.approx((45, -35.26439, 0), abs=.0001)
    view.idle("Testing reconnect")
    view.accept(Sample(1, 100, 104, (0, 1, 0), (0, 0, 0)))
    # With a quarter-turn mount, IMU +Y points toward the projected +X face.
    heights = [axis[2] for axis in matrix(view.cube.target)]
    assert heights == pytest.approx((2/sqrt(6), -1/sqrt(6), -1/sqrt(6)))
    assert not ss.profile_path(104).exists()


class Buffer:
    data = b""

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, n):
        result, self.data = self.data[:n], self.data[n:]
        return result

    def reset_input_buffer(self):
        self.data = b""


def test_fragmented_and_batched_samples():
    stream = ss.Stream()
    stream.port = Buffer()
    stream.port.data = b"partial record\nCUBE1,S,5,500,104,"
    assert stream.read() == []
    stream.port.data = (b"234,1,0,1,1,0,0,16384,-131,0,0\r\n"
                        b"CUBE1,S,6,600,104,234,1,0,1,1,0,0,16384,0,131,0\n")
    first, second = stream.read()
    assert first.gyro_dps == (-1, 0, 0)
    assert second.gyro_dps == (0, 1, 0)


@pytest.mark.parametrize("data, reason", [
    (b"CUBE1,E,NO_DEVICE,0,0\n", "NO_DEVICE"),
    (b"CUBE1,S,6,600,104,1,1,0,1,1,0,0,16384,0,131,0\n", "WHO_AM_I"),
    (b"X"*161, "Oversize"),
    (b"X"*2049, "backlog"),
])
def test_bad_usb_data_raises_and_clears(data, reason):
    stream = ss.Stream()
    stream.port = Buffer()
    stream.port.data = data
    with pytest.raises(ValueError, match=reason):
        stream.read()
    assert not stream.read()


def test_profile_round_trip_and_device_binding(monkeypatch, tmp_path):
    monkeypatch.setattr(ss, "PROFILE_DIR", tmp_path)
    profile = ss.Profile(ss.SERIAL, 104, "2026-12-23T20:51:00+00:00", 80, (-2., .5, 0.))
    profile.save()
    assert ss.load_profile(104) == profile
    for address, old, new in [(105, "", ""), (104, ss.SERIAL, "different"),
                              (104, "-2.0", "NaN"), (104, "{", "invalid")]:
        profile.save()
        data = ss.profile_path(104).read_text()
        ss.profile_path(address).write_text(data.replace(old, new))
        assert ss.load_profile(address) is None


def test_positive_yaw_rotates_x_toward_y():
    quarter_turn = (sqrt(.5), 0, 0, sqrt(.5))
    x, y, z = matrix(quarter_turn)
    assert x == pytest.approx((0, 1, 0))
    assert y == pytest.approx((-1, 0, 0))
    assert z == pytest.approx((0, 0, 1))
    opposite = tuple(-v for v in quarter_turn)
    assert blend(quarter_turn, opposite, .5) == pytest.approx(quarter_turn)
    halfway = blend((1, 0, 0, 0), opposite, .5)
    assert matrix(halfway)[0] == pytest.approx((sqrt(.5), sqrt(.5), 0))
