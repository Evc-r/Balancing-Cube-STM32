"""USB-only PA9 pulse bench. All reads during a burst are nonblocking."""
from dataclasses import dataclass
from enum import Enum, auto
import time

from motor_meter import check_pins
from sensor_session import Stream


@dataclass(frozen=True)
class Burst:
    hz: int
    direction: int
    seconds: int

    def __post_init__(self):
        if not (20 <= self.hz <= 500 and self.direction in (0, 1) and 3 <= self.seconds <= 10):
            raise ValueError("Invalid pulse settings")

    def profile(self, ms):
        scale = max(0, min(1000, ms, self.seconds * 1000 - ms))
        return 20 + (self.hz - 20) * scale // 1000


class State(Enum):
    CLOSED = auto()
    READY = auto()
    STARTING = auto()
    RUNNING = auto()
    STOPPING = auto()


class PulseSession:
    def __init__(self):
        self.stream = Stream()
        self.state = State.CLOSED
        self.buffer = bytearray()
        self.trace = []
        self.levels = 0
        self.result = ""

    def send(self, command):
        data = f"PULSE {command}\n".encode("ascii")
        if self.stream.port.write(data) != len(data):
            raise OSError("Incomplete USB write")

    def connect(self, wired):
        if self.state != State.CLOSED:
            raise ValueError("Already connected")
        self.stream.open()
        port = self.stream.port
        try:
            port.timeout = 0.1
            port.write_timeout = 0.15
            self.send("?")
            until = time.monotonic() + 2
            while time.monotonic() < until:
                if port.readline(160) == b"PULSE READY 1\n":
                    break
            else:
                raise OSError("No pulse firmware reply. Check USB and firmware.")
            check_pins(port, wired)
            port.timeout = 0
            self.buffer.clear()
            self.state = State.READY
            self.trace.clear()
            self.levels = 0
            self.result = "Pin check passed"
        except Exception:
            self.stream.close()
            raise

    def start(self, burst):
        if self.state != State.READY:
            raise ValueError("Connect and check pins first")
        self.burst = burst
        self.stream.port.reset_input_buffer()
        self.buffer.clear()
        self.trace.clear()
        self.levels = 0
        self.result = ""
        self.state = State.STARTING
        self.last_rx = self.last_tx = self.started = time.monotonic()
        self.send(f"RUN {burst.hz} {burst.direction} {burst.seconds}")

    def stop(self):
        if self.state in (State.RUNNING, State.STARTING):
            self.state = State.STOPPING
            self.last_tx = time.monotonic()
            self.send("STOP")

    def close(self):
        try:
            self.stop()
        finally:
            self.state = State.CLOSED
            self.stream.close()

    def accept(self, line, now):
        if line.startswith(b"CUBE1,"):
            return
        if line == b"PULSE OFF IDLE" and self.state == State.READY:
            return
        if line == b"PULSE OFF STOP" and self.state == State.STOPPING:
            self.result = "Stopped"
            self.state = State.READY
            return
        if self.state == State.STOPPING and (line.startswith(b"PULSE RUN ") or line == b"PULSE OFF DONE"):
            return
        if line == b"PULSE OFF DONE" and self.state == State.RUNNING:
            self.result = "Completed"
            self.state = State.READY
            return
        if line.startswith(b"PULSE RUN ") and self.state in (State.STARTING, State.RUNNING):
            fields = line.split()[2:]
            if len(fields) == 4 and all(f.isdigit() for f in fields):
                ms, hz, direction, levels = map(int, fields)
                if (0 <= ms <= self.burst.seconds * 1000 and 20 <= hz <= self.burst.hz
                        and direction == self.burst.direction and 0 <= levels <= 3
                        and (not self.trace or ms >= self.trace[-1][0])):
                    if self.state == State.STARTING:
                        self.last_tx = now
                    self.state = State.RUNNING
                    self.trace.append((ms, hz))
                    self.levels |= levels
                    self.last_rx = now
                    return
        raise OSError("Unexpected device reply  " + line[:65].decode("ascii", errors="replace"))

    def poll(self):
        if self.state == State.CLOSED:
            return
        try:
            now = time.monotonic()
            port = self.stream.port
            if port.in_waiting:
                self.buffer.extend(port.read(min(port.in_waiting, 2048)))
                while b"\n" in self.buffer:
                    line, _, self.buffer = self.buffer.partition(b"\n")
                    self.accept(bytes(line), now)
                if len(self.buffer) > 160:
                    raise OSError("Invalid USB frame")
            if self.state == State.STARTING and now - self.started > 1.5:
                raise OSError("Start unconfirmed")
            if self.state == State.STOPPING and now - self.last_tx > 1.5:
                raise OSError("Stop unconfirmed. Unplug USB.")
            if self.state == State.RUNNING:
                if now - self.last_rx > 0.4 or now - self.started > self.burst.seconds + 1.5:
                    raise OSError("Lost pulse telemetry")
                if now - self.last_tx >= 0.1:
                    self.send("PING")
                    self.last_tx = now
        except (OSError, ValueError):
            self.close()
            raise
