"""Read-only USB streaming and local calibration profiles for CubeScope."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

import serial
from serial.tools.list_ports import comports

from attitude import calibrate
from firmware.target import SERIAL
from imu import Sample, parse


PROFILE_DIR = Path(__file__).resolve().parent / "calibration"


@dataclass(frozen=True)
class Profile:
    serial_number: str
    address: int
    utc: str
    count: int
    bias_dps: tuple[float, float, float]

    @classmethod
    def measure(cls, samples: list[Sample], utc=None):
        bias = calibrate(samples)
        return cls(SERIAL, samples[0].address, utc or datetime.now(timezone.utc).isoformat(),
                   len(samples), bias)

    def save(self):
        path = profile_path(self.address)
        path.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as stream:
            tmp = Path(stream.name)
            json.dump(asdict(self), stream, indent=2, allow_nan=False)
            stream.write("\n")
        tmp.replace(path)


def profile_path(address):
    return PROFILE_DIR / f"{SERIAL}-{address:02X}.json"


def load_profile(address):
    try:
        obj = json.loads(profile_path(address).read_text(encoding="utf8"))
        obj["bias_dps"] = tuple(obj["bias_dps"])
        profile = Profile(**obj)
        datetime.fromisoformat(profile.utc)
        if (profile.serial_number == SERIAL and profile.address == address
                and profile.count >= 50 and len(profile.bias_dps) == 3
                and math.hypot(*profile.bias_dps) <= 10):
            return profile
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return None


class Stream:
    def __init__(self):
        self.port = None
        self.buffer = b""

    def open(self):
        if not SERIAL:
            raise OSError("Set the 12-digit USB serial in board-serial.txt and restart CubeScope.")
        matches = [p.device for p in comports() if (p.vid, p.pid, p.serial_number)
                   == (0x0483, 0x5740, SERIAL)]
        if len(matches) != 1:
            raise OSError("Waiting for the STM32 over USB")
        link = serial.Serial(None, baudrate=115200, timeout=0, write_timeout=1)
        link.port = matches[0]
        link.dtr, link.rts = True, False
        try:
            link.open()
            link.reset_input_buffer()
        except OSError as exc:
            link.close()
            raise OSError(f"{link.port} unavailable. Close other serial tools.") from exc
        self.port = link
        self.buffer = b""

    def close(self):
        if self.port:
            link, self.port = self.port, None
            link.close()

    def read(self):
        waiting = self.port.in_waiting
        if not waiting:
            return []
        if waiting > 2048:
            self.port.reset_input_buffer()
            self.buffer = b""
            raise ValueError("Serial backlog cleared")
        *lines, self.buffer = (self.buffer + self.port.read(waiting)).split(b"\n")
        if len(self.buffer) > 160 or any(len(line) > 160 for line in lines):
            self.buffer = b""
            raise ValueError("Oversize USB record")
        samples = []
        for line in lines:
            if not line.startswith(b"CUBE1,"):
                continue
            try:
                samples.append(parse(line.removesuffix(b"\r")))
            except AssertionError as exc:
                raise ValueError(str(exc).split(". ")[0]) from exc
        return samples
