from io import BytesIO

import pytest

from bus_scan import scan


class Port(BytesIO):
    timeout = write_timeout = 1

    def __init__(self, data):
        super().__init__(data)
        self.sent = []

    def write(self, data):
        self.sent.append(data)
        return len(data)

    def reset_input_buffer(self):
        self.seek(0)

    def read_until(self, delimiter, size):
        return self.readline(min(size, 21))


ERROR = b"CUBE1,E,NO_DEVICE,0,0\n"
SAMPLE = b"CUBE1,S,12,3456,104,234,1,0,1,1,2,-3,16384,0,-7,1\n"
OK = b"CUBE1,B,3,3,3,3,0,112,8100000000000000000000000180,OK,234,-1,OK,NACK\n"
EMPTY = b"CUBE1,B,3,3,3,3,0,112,0000000000000000000000000000,OK,-1,-1,NACK,NACK\n"


def test_scanner_once(capsys):
    port = Port(b"partial\n" + OK + ERROR + SAMPLE + ERROR + OK)
    scan(port)
    assert port.sent == [b"SCAN\n"]
    assert port.timeout == port.write_timeout == 1
    report = capsys.readouterr().out
    assert "0x08, 0x0F, 0x68, 0x77" in report
    assert "0xEA" in report


def test_ad0_high(capsys):
    scan(Port(SAMPLE + OK.replace(b"0180,OK,234,-1,OK,NACK", b"0280,OK,-1,234,NACK,OK")))
    assert "0x69" in capsys.readouterr().out


@pytest.mark.parametrize("data", [b"", b"unknown\n" + OK, b"CUBE1,X,boot\n", OK])
def test_no_command_without_matching_telemetry(data):
    port = Port(data)
    with pytest.raises(AssertionError, match="telemetry"):
        scan(port, timeout=0.01)
    assert port.sent == []


def test_firmware_missing_scan():
    port = Port(ERROR + ERROR)
    with pytest.raises(AssertionError, match="SCAN reply"):
        scan(port, timeout=0.01)
    assert port.sent == [b"SCAN\n"]


@pytest.mark.parametrize(("reply", "diagnosis"), [
    (EMPTY, "No address acknowledged"),
    (EMPTY.replace(b"3,3,3,3,0,112", b"2,2,2,2,1,0").replace(b",OK,", b",SDA_LOW,"), "SDA_LOW"),
    (OK.replace(b"234,-1,OK", b"-1,-1,BUSY"), "BUSY"),
    (OK.replace(b"234,-1,OK", b"-1,-1,TIMEOUT"), "TIMEOUT"),
    (OK.replace(b"234", b"113"), "0x71"),
    (OK.replace(b"0180", b"0280"), "ACK"),
    (OK.replace(b",112,", b",14,"), "incomplete"),
    (OK.replace(b",112,", b",113,"), "Invalid"),
    (OK.replace(b"0180", b"xyz"), "Invalid"),
])
def test_diagnostic_failure(reply, diagnosis):
    with pytest.raises(AssertionError, match=diagnosis):
        scan(Port(ERROR + reply))
