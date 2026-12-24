from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

import pulse_session
from motor_dashboard import Dashboard
from pulse_session import Burst, State


class FakePort:
    port = "test"
    timeout = 0

    def __init__(self):
        self.sent = []
        self.rx = bytearray()
        self.pairs = b"01 01 01"

    def write(self, data):
        self.sent.append(data)
        if data == b"PULSE ?\n":
            self.rx.extend(b"CUBE1,E,NO_DEVICE,0,0\nPULSE READY 1\n")
        if data == b"METER CHECK\n":
            self.rx.extend(b"METER CHECK " + self.pairs + b"\n")
        return len(data)

    def readline(self, size):
        return self.read(min(size, self.rx.index(10) + 1))

    def read(self, size):
        chunk = self.rx[:size]
        del self.rx[:size]
        return bytes(chunk)

    def reset_input_buffer(self):
        self.rx.clear()

    @property
    def in_waiting(self):
        return len(self.rx)

    def close(self):
        pass


@pytest.fixture
def bench(monkeypatch):
    app = QApplication.instance() or QApplication([])
    now = SimpleNamespace(value=0.0)
    monkeypatch.setattr(pulse_session, "time", SimpleNamespace(monotonic=lambda: now.value))
    port = FakePort()
    win = Dashboard()
    win.timer.stop()
    stream = win.session.stream
    monkeypatch.setattr(stream, "open", lambda: setattr(stream, "port", port))
    yield win, port, now
    win.close()


def test_unchecked_and_wrong_wiring_block_run(bench):
    win, port, _ = bench
    win.connect_button.click()
    win.go.click()
    assert not port.sent
    win.confirm.click()
    win.setup.setCurrentIndex(1)
    win.connect_button.click()
    assert win.session.state == State.CLOSED
    assert "PA9" in win.status.text()
    assert not win.go.isEnabled()
    assert port.sent == [b"PULSE ?\n", b"METER CHECK\n"]


def test_profile_and_run(bench):
    win, port, now = bench
    port.pairs = b"11 00 00"
    win.confirm.click()
    win.setup.setCurrentIndex(1)
    win.connect_button.click()
    win.hz.setValue(200)
    win.seconds.setValue(3)
    win.direction.setCurrentIndex(1)
    assert [win.plot.burst.profile(ms) for ms in (0, 500, 1500, 2500, 3000)] == [20, 110, 200, 110, 20]
    win.go.click()
    assert port.sent[-1] == b"PULSE RUN 200 1 3\n"
    assert not win.direction.isEnabled() and not win.go.isEnabled()
    port.rx.extend(b"CUBE1,S,1\nPULSE RU")
    win.poll()
    assert win.session.state == State.STARTING
    port.rx.extend(b"N 0 20 1 0\n")
    win.poll()
    now.value += 0.11
    win.poll()
    assert port.sent[-1] == b"PULSE PING\n"
    port.rx.extend(b"PULSE RUN 110 39 1 3\n")
    win.poll()
    assert win.number.text() == "39 Hz"
    assert win.plot.trace == [(0, 20), (110, 39)]
    assert "LOW and HIGH" in win.readback.text()
    port.rx.extend(b"PULSE OFF DONE\nPULSE OFF IDLE\n")
    win.poll()
    assert win.go.isEnabled() and "Completed" in win.status.text()
    assert win.number.text() == "0 Hz"


def test_stop_waits_for_ack(bench):
    win, port, _ = bench
    win.confirm.click()
    win.connect_button.click()
    win.go.click()
    win.stop_button.click()
    assert port.sent[-1] == b"PULSE STOP\n"
    assert not win.go.isEnabled()
    port.rx.extend(b"PULSE RUN 0 20 0 0\nPULSE OFF STOP\n")
    win.poll()
    assert win.go.isEnabled() and "Stopped" in win.status.text()


@pytest.mark.parametrize("problem", [b"", b"PULSE RUN 103 100 1 3\n", b"PULSE OFF WATCHDOG\n",
                                     b"PULSE RUN 105 501 0 3\n", b"!" * 161])
def test_loss_or_invalid_telemetry_stops_and_disconnects(bench, problem):
    win, port, now = bench
    win.confirm.click()
    win.connect_button.click()
    win.go.click()
    port.rx.extend(b"PULSE RUN 0 20 0 0\n")
    win.poll()
    now.value += 0.45
    port.rx.extend(problem)
    win.poll()
    assert win.session.state == State.CLOSED and not win.confirm.isChecked()
    assert port.sent[-1] == b"PULSE STOP\n"
    assert not win.go.isEnabled()


@pytest.mark.parametrize("settings", [(19, 0, 3), (501, 1, 3), (100, 2, 3), (20, 1, 2), (40, 0, 11)])
def test_reject_invalid_settings(settings):
    with pytest.raises(ValueError):
        Burst(*settings)
