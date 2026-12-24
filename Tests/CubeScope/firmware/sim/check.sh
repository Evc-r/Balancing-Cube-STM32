#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exe=$(mktemp)
trap 'rm -f "$exe"' EXIT
g++ -std=c++17 -I. -Wall -Wextra -Werror main.cpp -o "$exe"
PYTHONPATH=../.. python3 - "$exe" <<'PY'
from io import BytesIO
import subprocess
import sys
from imu import capture, check_stationary
from bus_scan import scan

subprocess.run([sys.argv[1], "meter"], check=True, timeout=3)
subprocess.run([sys.argv[1], "pulse"], check=True, timeout=3)

class Replay(BytesIO):
    timeout = 1.0
    write_timeout = 1.0
    def write(self, data):
        assert data==b"SCAN\n"
        return len(data)
    def reset_input_buffer(self):
        self.seek(0)
    def read_until(self, end, size):
        return self.readline(size)

for scenario in ("normal", "ad0", "missing", "identity", "stale", "short"):
    data = subprocess.check_output([sys.argv[1], scenario], timeout=3)
    print(scenario, data.splitlines()[0].decode())
    if scenario in ("normal", "ad0"):
        window = capture(Replay(data))
        check_stationary(window)
        assert window[0].address == (105 if scenario == "ad0" else 104)
        assert window[0].gyro_dps[0] == -1.0
        assert window[-1].accel_g[0] == 20 / 16384
    else:
        stage = {"missing":"NO_DEVICE", "identity":"WHO_AM_I",
                 "stale":"NOT_READY", "short":"READ"}[scenario]
        assert all(line.startswith(f"CUBE1,E,{stage},".encode()) for line in data.splitlines())
        try:
            capture(Replay(data))
        except AssertionError as exc:
            assert f"Firmware fault {stage}" in str(exc)
        else:
            raise RuntimeError("Host accepted a fault")

for scenario, fault in [("normal",None),("ad0",None),("identity","0x71"),
                        ("missing","No address"),("held","SDA_LOW"),("busy","BUSY")]:
    data = subprocess.check_output([sys.argv[1], scenario, "scan"], timeout=3)
    assert data.splitlines()[-1].startswith(b"CUBE1,B,")
    if fault is None:
        scan(Replay(data))
    else:
        try:
            scan(Replay(data))
        except AssertionError as exc:
            assert fault in str(exc), str(exc)
        else:
            raise RuntimeError("Host accepted invalid scan")
PY
