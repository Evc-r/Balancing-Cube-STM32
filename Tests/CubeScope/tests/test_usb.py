"""USB checks for the connected STM32. These never send application data."""


def test_usb_identity(stm32_port, pytestconfig):
    assert (stm32_port.vid, stm32_port.pid) == (0x0483, 0x5740)
    assert stm32_port.serial_number == pytestconfig.getoption("--usb-serial")
    print(f"Found {stm32_port.device}  USB 0483:5740  S/N {stm32_port.serial_number}")


def test_serial_access(board, pytestconfig):
    assert board.is_open
    expected = pytestconfig.getoption("--expect-text")
    if expected is not None:
        assert expected, "Supply nonempty text for --expect-text"
        marker = expected.encode("utf-8")
        sample = board.read_until(marker, size=65536)
        assert marker in sample, f"Missing {marker!r} on {board.port}. Last bytes: {sample[-128:]!r}"
        print(f"Received {marker!r} on {board.port}")
        return

    sample = board.read(128)
    if sample:
        print(f"Received on {board.port}: {sample!r}")
    else:
        print(f"{board.port} opened. No application bytes during the listen window.")
