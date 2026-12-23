"""Select only the requested STM32 and release its port after each test."""

import math

import pytest
import serial
from serial.tools.list_ports import comports

from firmware.target import SERIAL


def pytest_addoption(parser):
    group = parser.getgroup("STM32")
    group.addoption("--usb-serial", default=SERIAL, help="STM32 USB serial number")
    group.addoption("--baud", type=int, default=115200, help="Host serial bit rate")
    group.addoption("--listen", type=float, default=1.0, help="Read timeout in seconds")
    group.addoption("--expect-text", help="Require this literal UTF-8 text from the board")
    group.addoption("--imu", action="store_true", help="Check the stationary ICM-20948 diagnostic stream")
    group.addoption("--bare", action="store_true", help="Expect CUBE1 NO_DEVICE on the STM32 alone")
    group.addoption("--scan", action="store_true", help="Scan I2C 0x08 through 0x77 and check ICM-20948 identity")


MODES = {"test_bare.py": "--bare", "test_imu.py": "--imu", "test_scan.py": "--scan"}


def pytest_configure(config):
    if sum(config.getoption(mode) for mode in MODES.values()) > 1:
        raise pytest.UsageError("Choose only one of --bare, --imu and --scan.")


def pytest_ignore_collect(collection_path, config):
    mode = MODES.get(collection_path.name)
    if mode and not config.getoption(mode):
        return True


@pytest.fixture(scope="session")
def stm32_port(pytestconfig):
    serial_number = pytestconfig.getoption("--usb-serial")
    if not serial_number:
        pytest.fail("Set board-serial.txt or pass --usb-serial.", pytrace=False)
    devices = [p for p in comports() if (p.vid, p.pid) == (0x0483, 0x5740)]
    matches = [p for p in devices if p.serial_number == serial_number]
    if len(matches) != 1:
        seen = ", ".join(f"{p.device} ({p.serial_number})" for p in devices)
        pytest.fail(
            f"Expected one STM32 0483:5740 with serial {serial_number!r}. "
            f"Detected STM32 ports: {seen or 'none'}. Check USB or use --usb-serial.",
            pytrace=False,
        )
    return matches[0]


@pytest.fixture
def board(stm32_port, pytestconfig):
    timeout = pytestconfig.getoption("--listen")
    baud = pytestconfig.getoption("--baud")
    if not math.isfinite(timeout) or timeout <= 0 or baud <= 0:
        raise pytest.UsageError("--listen and --baud must be positive and finite")

    link = serial.Serial(port=None, baudrate=baud, timeout=timeout, write_timeout=1)
    link.port = stm32_port.device
    link.dtr = any(pytestconfig.getoption(mode) for mode in MODES.values())
    link.rts = False
    try:
        link.open()
    except serial.SerialException as exc:
        pytest.fail(
            f"Cannot open {link.port}. Close other serial monitors and retry. {exc}",
            pytrace=False,
        )
    try:
        yield link
    finally:
        link.close()
