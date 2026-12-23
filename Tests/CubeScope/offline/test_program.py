"""Exercise the backup and verify workflow without invoking a USB tool."""
from hashlib import sha256
from pathlib import Path
import struct

import pytest

from firmware import program


def test_unconfigured_serial_blocks_usb(monkeypatch):
    monkeypatch.setattr(program, "SERIAL", "")
    monkeypatch.setattr(program, "cube", lambda *args: pytest.fail("USB access without serial"))
    with pytest.raises(RuntimeError, match="board-serial.txt"):
        program.check_target()


@pytest.fixture
def target(tmp_path, monkeypatch):
    folder = tmp_path / "firmware"
    folder.mkdir()
    image = struct.pack("<II", 0x20020000, 0x08000011) + bytes(256)
    (folder / "CubeIMU.bin").write_bytes(image)
    (folder / "CubeIMU.sha256").write_text(sha256(image).hexdigest() + "  CubeIMU.bin\n")
    monkeypatch.setattr(program, "SERIAL", "ABCDEF123456")
    monkeypatch.setattr(program, "HERE", folder)
    original = struct.pack("<II", 0x20020000, 0x08001235) + b"\xff" * (524288 - 8)
    state = dict(data=original, reads=0, writes=0, fault=None)

    def simulated_cli(*args):
        if args == ("-l", "usb"):
            return "USB1 " + ("wrong" if state["fault"] == "serial" else "ABCDEF123456")
        assert args[:3] == ("-c", "port=USB1", "sn=ABCDEF123456")
        if len(args) == 3:
            if state["fault"] == "default_size":
                return "Device ID   : 0x431\nNVM size    : 512 KBytes (default)"
            return "Device ID : 0x431\nFlash size : 512 KBytes"
        if args[3] == "-u":
            assert args[4] == "0x08000000"
            state["reads"] += 1
            data = state["data"][:int(args[5])]
            if state["fault"] == "short":
                data = data[:-10]
            if state["fault"] == "mismatch" and state["reads"] == 2:
                data = data[:-1] + b"\x00"
            Path(args[6]).write_bytes(data)
            return ""
        assert args[3] == "-d" and args[5:] == ("0x08000000", "-v")
        assert state["reads"] == 2
        backup, = tmp_path.glob("backups/*/original.bin")
        assert backup.read_bytes() == original
        assert backup.with_suffix(".sha256").read_text().split()[0] == sha256(original).hexdigest()
        state["writes"] += 1
        if state["fault"] != "badwrite":
            state["data"] = Path(args[4]).read_bytes()
        return ""

    monkeypatch.setattr(program, "cube", simulated_cli)
    return state


def test_backup_only(target):
    program.program(False)
    assert target["reads"] == 2 and target["writes"] == 0


def test_verified_flash(target):
    program.program(True)
    assert target["reads"] == 3 and target["writes"] == 1


@pytest.mark.parametrize("fault", ["serial", "short", "mismatch", "checksum"])
def test_no_write_on_bad_target_or_backup(target, fault):
    target["fault"] = fault
    if fault == "checksum":
        (program.HERE / "CubeIMU.bin").write_bytes(b"modified")
    with pytest.raises(RuntimeError):
        program.program(True)
    assert target["writes"] == 0


def test_readback_fails(target):
    target["fault"] = "badwrite"
    with pytest.raises(RuntimeError, match="Readback failed"):
        program.program(True)


def test_dfu_default_size_requires_matching_geometry(target, monkeypatch):
    target["fault"] = "default_size"
    monkeypatch.setattr(program, "dfu_layout", lambda: "@Internal Flash  /0x08000000/04*016Kg,01*064Kg,01*128Kg")
    with pytest.raises(RuntimeError):
        program.program(True)
    assert target["writes"] == 0
    monkeypatch.setattr(program, "dfu_layout", lambda: "@Internal Flash  /0x08000000/04*016Kg,01*064Kg,03*128Kg")
    program.program(True)
    assert target["writes"] == 1
