def test_firmware_without_imu(board):
    board.reset_input_buffer()
    board.timeout = 3.0
    record = b"CUBE1,E,NO_DEVICE,0,0\n"
    data = board.read_until(record, size=1024)
    assert data.endswith(record), f"Expected CUBE1 NO_DEVICE on bare board. Received {data[-160:]!r}"
    print("CubeIMU is running. No sensor detected, as expected for the bare board.")
