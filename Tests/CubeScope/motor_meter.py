"""Manual DC logic checks for the V1.02 M2 header. No motor or battery."""
import math
import time
import tkinter as tk
from tkinter import ttk

from sensor_session import Stream


PINS = (("PA9", "Speed", 6), ("PB13", "Direction", 2), ("PB15", "Brake", 4))


def exchange(port, request, expected=None):
    port.reset_input_buffer()
    data = f"METER {request}\n".encode()
    if port.write(data) != len(data):
        raise OSError("Incomplete USB write")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        line = port.readline(160)
        if line.startswith(b"METER "):
            if expected is not None and line != f"METER {expected}\n".encode():
                raise OSError("Pin check or reply failed. Disconnect USB and inspect wiring.")
            return line[6:].decode("ascii", errors="replace").rstrip("\n")
    raise OSError("No meter reply. Check USB and firmware.")


def a9_trace(port):
    fields = exchange(port, "A9").split()
    if (len(fields) != 9 or fields[0] != "A9" or
            any(len(bits) != 5 or set(bits) - {"0", "1"} for bits in fields[1:6])):
        raise OSError("Invalid A9 diagnostic report")
    if fields[6:] != ["02010", "00000", "0"]:
        raise OSError("A9 pin configuration or direct input register mismatch")
    return fields[1:6]


def a9_summary(samples):
    def level(bits):
        return {"00000": "LOW", "11111": "HIGH"}.get(bits, f"changed ({bits})")
    return ", ".join(f"{phase} {level(bits)}" for phase, bits in
                     zip(("idle", "pull-down", "released", "pull-up", "final"), samples))


def check_pins(port, wired):
    result = exchange(port, "CHECK").split()
    if not wired and result == ["OK"]:
        return  # First meter build reported a single result for the bare board.
    if result == ["FAULT"]:
        raise OSError("Bare pin check failed. Unplug USB and check A9, B13 and B15.")
    if len(result) != 4 or result[0] != "CHECK":
        raise OSError("Missing pin report. Check the meter firmware.")
    # On V1.02, R18 pulls PA9 up. Q4 and Q1 load PB13 and PB15 respectively.
    expected = ("11", "00", "00") if wired else ("01", "01", "01")
    failed = [f"{pin} ({pair})" for (pin, _, _), pair, target in zip(PINS, result[1:], expected)
              if pair != target]
    if failed:
        if wired and result[1:] == ["01", "00", "00"]:
            try:
                detail = a9_summary(a9_trace(port))
            except OSError as exc:
                detail = str(exc)
            raise OSError(f"PA9 (01). Outputs blocked. A9 retest showed {detail}.")
        raise OSError("Check wiring with USB off. Unexpected pull readings on " + ", ".join(failed))


class Meter:
    def __init__(self, root):
        self.root = root
        self.link = Stream()
        self.deadline = None
        self.status = tk.StringVar(value="Disconnected  ·  Outputs disabled")
        self.confirm = tk.BooleanVar()
        self.wired = tk.BooleanVar()
        root.title("CubeScope   |   Motor 2   •   DC meter")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=20)
        frame.grid()
        ttk.Label(frame, text="Motor 2    /    USB only", font=("Segoe UI", 16, "bold")).grid(
            row=0, columnspan=4, sticky="w")
        ttk.Label(frame, text="DC volts     •     Black probe on GND     •     Red on the selected STM32 pin").grid(
            row=1, columnspan=4, sticky="w", pady=(4, 14))
        self.check = ttk.Checkbutton(frame, text="LiPo and all motors unplugged. PA8 is disconnected.",
                                     variable=self.confirm)
        self.check.grid(row=2, columnspan=4, sticky="w")
        self.mode = ttk.Checkbutton(frame, variable=self.wired,
                                    text="All three J2 jumpers fitted after bare pin tests")
        self.mode.grid(row=3, columnspan=4, sticky="w")
        self.connect = ttk.Button(frame, text="Connect and check pins", command=self.open)
        self.connect.grid(row=4, columnspan=4, sticky="ew", pady=12)
        self.buttons = []
        for i, (pin, signal, pad) in enumerate(PINS, 5):
            ttk.Label(frame, text=pin, font=("Consolas", 12, "bold")).grid(row=i, column=0, sticky="w")
            ttk.Label(frame, text=f"{signal}   ·   J2 pin {pad}").grid(row=i, column=1, sticky="w", padx=10)
            for value, label in enumerate(("LOW   0 V", "HIGH   3.3 V")):
                button = ttk.Button(frame, text=label, width=14, state="disabled",
                                    command=lambda p=pin, v=value: self.drive(p, v))
                button.grid(row=i, column=value + 2, padx=3, pady=5)
                self.buttons.append(button)
        ttk.Label(frame, textvariable=self.status, wraplength=410, font=("Segoe UI", 10, "bold")).grid(
            row=8, columnspan=4, sticky="w", pady=12)
        ttk.Button(frame, text="STOP   /   Release pins and disconnect   (Esc)", command=self.stop).grid(
            row=9, columnspan=4, sticky="ew")
        root.bind("<Escape>", lambda _: self.stop())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.tick)

    def open(self):
        if not self.confirm.get():
            self.status.set("Confirm the USB-only setup first.")
            return
        try:
            self.link.open()
            self.link.port.timeout = 0.1
            exchange(self.link.port, "?", "OFF")
            check_pins(self.link.port, self.wired.get())
        except OSError as exc:
            self.stop(str(exc))
            return
        for widget in (self.check, self.mode, self.connect):
            widget.configure(state="disabled")
        for button in self.buttons:
            button.configure(state="normal")
        self.status.set("Pins released. Choose one level for 25 seconds.")

    def drive(self, pin, value):
        command = f"{pin} {value}"
        try:
            exchange(self.link.port, command, command)
        except OSError as exc:
            self.stop(str(exc))
            return
        self.target = f"{pin}   •   Expect {'3.3' if value else '0'} V"
        self.deadline = time.monotonic() + 25
        for button in self.buttons:
            button.configure(state="disabled")

    def tick(self):
        port = self.link.port
        if port:
            try:
                if self.deadline is not None:
                    remaining = math.ceil(self.deadline - time.monotonic())
                    if remaining <= 0 or port.in_waiting:
                        exchange(port, "STOP", "OFF")
                        self.deadline = None
                        self.status.set("Pins released. Choose another level.")
                        for button in self.buttons:
                            button.configure(state="normal")
                    else:
                        self.status.set(f"{self.target}    /    {remaining} s left")
                elif port.in_waiting:
                    port.reset_input_buffer()
            except OSError as exc:
                self.stop(str(exc))
        self.root.after(100, self.tick)

    def stop(self, message=None):
        if self.link.port:
            try:
                exchange(self.link.port, "STOP", "OFF")
            except OSError:
                message = message or "STOP unconfirmed. Unplug USB."
            finally:
                self.link.close()
        self.deadline = None
        self.confirm.set(False)
        self.wired.set(False)
        for button in self.buttons:
            button.configure(state="disabled")
        for widget in (self.check, self.mode, self.connect):
            widget.configure(state="normal")
        self.status.set(message or "Disconnected  ·  Outputs disabled")

    def close(self):
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Meter(window)
    window.mainloop()
