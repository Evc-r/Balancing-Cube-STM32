"""Back up this F411CE in DFU mode. Writing requires an explicit --flash."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from usbx import ControlTransfer, Recipient, RequestType, USBError, usb

if __package__:
    from .target import SERIAL
else:
    from target import SERIAL

HERE = Path(__file__).resolve().parent
SIZE = 512 * 1024
BASE = "0x08000000"


def cube(*args):
    tool = shutil.which("STM32_Programmer_CLI")
    if not tool:
        raise RuntimeError("Install STM32CubeProgrammer and add its bin directory to PATH.")
    result = subprocess.run([tool, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=120, text=True, errors="replace")
    print(result.stdout, flush=True)
    if result.returncode or re.search(r"\berror\s*:", result.stdout, re.I):
        raise RuntimeError("CubeProgrammer failed. Inspect device mode, driver and read protection.")
    return result.stdout


def validate_vectors(data):
    sp, reset = struct.unpack_from("<II", data)
    if not (0x20000000 < sp <= 0x20020000 and sp % 4 == 0
            and reset & 1 and 0x08000000 < reset < 0x08000000 + len(data)):
        raise RuntimeError("Unexpected STM32 stack pointer or reset vector. Stopping.")


def dfu_layout():
    device = usb.find_device(vid=0x0483, pid=0xDF11, serial=SERIAL)
    if device is None:
        raise RuntimeError("DFU board disconnected during the size check.")
    cfg = device.configuration_descriptor
    while len(cfg) >= 9 and 2 <= cfg[0] <= len(cfg):
        if cfg[1:4] == b"\x04\x00\x00" and cfg[0] >= 9 and cfg[8]:
            request = ControlTransfer(RequestType.STANDARD, Recipient.DEVICE, 6, 0x300 | cfg[8], 0x0409)
            device.open()
            try:
                device.claim_interface(0)
                return device.control_transfer_in(request, 255)[2:].decode("utf-16le")
            finally:
                device.close()
        cfg = cfg[cfg[0]:]
    raise RuntimeError("No DFU flash layout descriptor found.")


def connect(*args):
    return cube("-c", "port=USB1", f"sn={SERIAL}", *args)


def check_target():
    if not SERIAL:
        raise RuntimeError("Set your STM32's 12-digit hex serial in board-serial.txt first.")
    listing = cube("-l", "usb")
    if SERIAL not in listing.upper() or re.search(r"\bUSB[2-9]\b", listing, re.I):
        raise RuntimeError(f"Expected only DFU board {SERIAL}. Hold BOOT0, tap NRST, then release BOOT0.")
    info = connect()
    if not re.search(r"Device ID\s*:\s*0x0*431\b", info, re.I):
        raise RuntimeError("Expected STM32F411 device ID 0x431.")
    size = re.search(r"(?:Flash|NVM) size\s*:\s*512\s*K[^\n]*", info, re.I)
    if not size:
        raise RuntimeError("Could not confirm 512 KiB of flash.")
    if "default" in size.group().lower():
        layout = dfu_layout().replace(" ", "")
        if layout != "@InternalFlash/0x08000000/04*016Kg,01*064Kg,03*128Kg":
            raise RuntimeError("DFU flash layout does not match the F411CE.")


def read_flash(path, size):
    connect("-u", BASE, str(size), str(path))
    data = path.read_bytes()
    if len(data) != size:
        raise RuntimeError(f"Expected {size} bytes. Got {len(data)}.")
    return data


def program(flash):
    image = (HERE / "CubeIMU.bin").read_bytes()
    if sha256(image).hexdigest() != (HERE / "CubeIMU.sha256").read_text().split()[0]:
        raise RuntimeError("Diagnostic image checksum mismatch.")
    validate_vectors(image)
    if len(image) > SIZE:
        raise RuntimeError("Image exceeds internal flash.")
    check_target()
    folder = HERE.parent / "backups" / (SERIAL + datetime.now().strftime("-%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True)
    path = folder / "original.bin"
    original = read_flash(path, SIZE)
    validate_vectors(original)
    with TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        if read_flash(tmp / "second.bin", SIZE) != original:
            raise RuntimeError("Flash reads differ. No write attempted.")
        checksum = sha256(original).hexdigest()
        (folder / "original.sha256").write_text(f"{checksum}  original.bin\n")
        print(f"Verified backup {path}\nSHA-256 {checksum}", flush=True)
        if not flash:
            return
        if original.startswith(image):
            print("Image already installed.")
            return
        check_target()
        staged = tmp / "CubeIMU.bin"
        staged.write_bytes(image)
        connect("-d", str(staged), BASE, "-v")
        if read_flash(tmp / "verify.bin", len(image)) != image:
            raise RuntimeError("Readback failed. Leave the board in DFU and keep the backup.")
        print("Verified diagnostic image. Release BOOT0 and tap NRST.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flash", action="store_true", help="Replace firmware after a verified backup")
    try:
        program(parser.parse_args().flash)
    except (RuntimeError, OSError, USBError, subprocess.SubprocessError, struct.error) as exc:
        sys.exit(str(exc))
