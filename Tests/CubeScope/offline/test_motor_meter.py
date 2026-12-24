from collections import deque

import pytest

from motor_meter import check_pins, exchange


class Port:
    def __init__(self, reply):
        self.lines = deque([b"CUBE1,E,NO_DEVICE,0,0\n", reply])
        self.sent = []

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.sent.append(data)
        return len(data)

    def readline(self, size):
        return self.lines.popleft()[:size]


@pytest.mark.parametrize("wired,pairs", [(False, "01 01 01"), (True, "11 00 00")])
def test_check_only_uses_weak_pulls(wired, pairs):
    port = Port(f"METER CHECK {pairs}\n".encode())
    check_pins(port, wired)
    assert port.sent == [b"METER CHECK\n"]


@pytest.mark.parametrize("wired,reply,reason", [
    (False, "CHECK 11 01 01", "PA9"),
    (False, "CHECK 01 00 01", "PB13"),
    (False, "CHECK 01 01 11", "PB15"),
    (True, "CHECK 01 01 01", "PA9"),
    (False, "CHECK 01 01", "Missing"),
    (False, "FAULT", "Bare pin check failed"),
    (True, "OK", "Missing"),
])
def test_block_unexpected_loads_and_bad_reports(wired, reply, reason):
    port = Port(f"METER {reply}\n".encode())
    with pytest.raises(OSError, match=reason):
        check_pins(port, wired)
    assert port.sent == [b"METER CHECK\n"]


def test_wrong_readback_fails():
    port = Port(b"METER PB13 0\n")
    with pytest.raises(OSError, match="failed"):
        exchange(port, "PB13 1", "PB13 1")
    assert port.sent == [b"METER PB13 1\n"]


def test_idle_high_does_not_override_failed_j2_pull():
    port = Port(b"METER CHECK 01 00 00\n")
    port.lines.append(b"METER A9 11111 00000 11111 11111 11111 02010 00000 0\n")
    with pytest.raises(OSError, match="PA9.*idle HIGH.*pull-down LOW.*released HIGH"):
        check_pins(port, True)
    assert port.sent == [b"METER CHECK\n", b"METER A9\n"]


@pytest.mark.parametrize("trailer", ["02010 00000 1", "00000 00000 0", "02010 00200 0", ""])
def test_untrusted_a9_diagnostic_still_blocks_drive(trailer):
    port = Port(b"METER CHECK 01 00 00\n")
    port.lines.append(f"METER A9 11111 00000 11111 11111 11111 {trailer}\n".encode())
    with pytest.raises(OSError, match="Outputs blocked"):
        check_pins(port, True)
    assert port.sent == [b"METER CHECK\n", b"METER A9\n"]
