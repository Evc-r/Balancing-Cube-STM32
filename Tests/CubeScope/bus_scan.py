"""Run an opt-in I2C diagnostic with .\\run.cmd --scan."""

import re
from time import monotonic


def request_scan(board, timeout):
    deadline = monotonic() + timeout
    previous = board.timeout, board.write_timeout
    sent = False
    pending = b""
    try:
        board.reset_input_buffer()
        while (remaining := deadline - monotonic()) > 0:
            board.timeout = min(remaining, 0.15)
            pending += board.read_until(b"\n", size=161 - len(pending))
            assert len(pending) <= 160, "Oversize serial record"
            if not pending.endswith(b"\n"):
                continue
            line, pending = pending[:-1].removesuffix(b"\r"), b""
            if sent and line.startswith(b"CUBE1,B,"):
                return line
            if not sent and re.fullmatch(rb"CUBE1,(?:E,[A-Z0-9_]+,\d+,-?\d+|S(?:,-?\d+){14})", line):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                board.write_timeout = min(remaining, 1)
                if board.write(b"SCAN\n") != 5:
                    raise AssertionError("Incomplete SCAN request")
                sent = True
    finally:
        board.timeout, board.write_timeout = previous
    if sent:
        raise AssertionError("No SCAN reply. Check that CubeIMU includes the scanner.")
    raise AssertionError("No CUBE1 telemetry. No command sent. Check USB and firmware.")


def scan(board, timeout=5.0):
    line = request_scan(board, timeout)
    assert re.fullmatch(
        rb"CUBE1,B,(?:[0-3],){4}[01],\d{1,3},[0-9a-fA-F]{28},"
        rb"(OK|SCL_LOW|SDA_LOW|BOTH_LOW|TIMEOUT|DATA_LOW|DRIVE_FAIL)"
        rb"(?:,(?:-1|\d{1,3})){2}(?:,(?:OK|NACK|BUSY|TIMEOUT|ERROR|SKIPPED)){2}", line
    ), f"Invalid scan record {line!r}"
    _, _, pre, free, down, up, busy, done, bitmap, status, a, b, hal68, hal69 = line.decode().split(",")
    count = int(done)
    ids = int(a), int(b)
    assert count <= 112 and max(ids) <= 255, f"Invalid scan value in {line!r}"
    bits = int.from_bytes(bytes.fromhex(bitmap), "little")
    acks = [8 + i for i in range(112) if bits & (1 << i)]
    print(f"Address scan {status}, {count}/112 complete, I2C1 BUSY={busy}")
    print("ACK " + (", ".join(f"0x{x:02X}" for x in acks) or "none"))
    for name, mask in (("PB8 SCL", 2), ("PB7 SDA", 1)):
        levels = ["HIGH" if int(n) & mask else "LOW" for n in (pre, free, down, up)]
        print(f"{name} before={levels[0]} released={levels[1]} pull-down={levels[2]} pull-up={levels[3]}")
        if levels[3] == "LOW":
            print(f"{name} stays low with weak pull-up. Check for a short or a device holding it low.")
        elif levels[2] == "LOW":
            print(f"{name} follows weak bias. Check continuity to the PCB pull-up and supply.")
    readings = []
    found = False
    for address, ident, result in zip((0x68, 0x69), ids, (hal68, hal69)):
        value = f"0x{ident:02X}" if ident >= 0 else "unread"
        readings.append(f"0x{address:02X} HAL={result} WHO_AM_I={value}")
        if address in acks and ident == 0xEA and result == "OK":
            found = True
    detail = ", ".join(readings)
    print(detail)
    assert status == "OK" and count == 112, f"Scan incomplete ({status}, {count}/112). Check PB8 and PB7."
    assert acks, f"No address acknowledged. Check power, common ground, SCL/SDA routing and nCS. {detail}"
    assert found, f"Expected ACK and WHO_AM_I 0xEA at the same address. {detail}"
