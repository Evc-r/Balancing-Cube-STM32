"""Opt-in tests for USB power only, no motors, PA8/PA9/PB13/PB15 all bare."""
import os
import time

import pytest

from motor_meter import check_pins
from pulse_session import Burst, PulseSession, State


@pytest.fixture
def link():
    if os.environ.get("CUBESCOPE_PULSE_TEST") != "USB_ONLY_BARE_PINS":
        pytest.skip("Requires explicit USB-only bare-pin confirmation")
    session = PulseSession()
    try:
        session.connect(False)
        yield session
    finally:
        session.close()


def wait_until(link, condition, timeout):
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, link.state
        link.poll()
        time.sleep(0.01)


@pytest.mark.parametrize("target,direction", [(100, 0), (500, 1)])
def test_burst(link, target, direction):
    link.start(Burst(target, direction, 3))
    wait_until(link, lambda: link.state == State.READY, 5)
    assert link.result == "Completed"
    assert link.levels == 3
    assert link.trace[0] == (0, 20)
    assert max(hz for _, hz in link.trace) == target
    assert link.trace[-1][1] < target
    print(f"PB13={direction}, peak setpoint {target} Hz, both PA9 levels observed")


def test_stop(link):
    link.start(Burst(200, 1, 6))
    wait_until(link, lambda: link.levels == 3, 2)
    link.stop()
    wait_until(link, lambda: link.state == State.READY, 2)
    assert link.result == "Stopped"
    link.stream.port.timeout = 0.1
    check_pins(link.stream.port, False)


def test_no_heartbeat(link):
    link.start(Burst(100, 0, 6))
    wait_until(link, lambda: link.state == State.RUNNING, 2)
    port = link.stream.port
    port.timeout = 1
    start = time.monotonic()
    # A raw read intentionally stops sending the dashboard heartbeat.
    assert port.readline() == b"PULSE OFF WATCHDOG\n"
    elapsed = time.monotonic() - start
    print(f"Watchdog response after {elapsed:.3f} s")
    assert 0.30 < elapsed < 1
    check_pins(port, False)
