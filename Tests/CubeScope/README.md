# Balancing cube | STM32F411CE and ICM-20948

## First run

Open PowerShell in `Tests/CubeScope` on Windows with Python 3.14 installed.
You can run the offline tests before connecting a board.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.cmd offline
```

For hardware use, create `board-serial.txt` here with only the STM32's
12 hexadecimal USB serial digits on one line. Use the serial shown by
STM32CubeProgrammer in DFU mode or, with CubeIMU already installed, run
`.\.venv\Scripts\python.exe -m serial.tools.list_ports -v` and look for
`SER=` on the STM32 port. Restart the viewer after editing this file.
Board identity, calibration files and flash backups stay local.

If your board needs the diagnostic firmware, follow [Install CubeIMU](#install-cubeimu).
If it already runs CubeIMU, skip flashing and check [the IMU wiring](#connect-the-imu).

## Live orientation with CubeScope

Double-click **CubeScope.cmd** in this folder. With CubeIMU running, the
viewer finds the configured STM32 on USB and shows **Live** when
valid frames arrive. Keep the LiPo and motors disconnected for this bench test.
Click **Disconnect** before running hardware pytest or opening another serial
tool. Click **Connect** to resume. The viewer retries automatically after
USB loss.

1. Rest the PCB on a stable surface while the viewer establishes tilt. The
   saved profile, if present, loads from `calibration/<serial>-<address>.json`.
2. To refresh it, click **Calibrate gyro** and leave the sensor motionless
   for 80 samples (about eight seconds). A level surface is optional.
   Cancellation, detected movement or missing data leaves the old file intact.
   A slow steady turn can be mistaken for bias, so avoid holding it by hand.
   Recalibrate after swapping sensors or if the warmed-up board drifts.
3. Turn the board gently and watch the labeled cube axes. Drag to orbit
   the camera, scroll to zoom and click **Reset view** to restore the camera.
   **Zero yaw** makes the present heading zero while preserving tilt.

The PC subtracts the three stationary gyro means in degrees per second
and integrates rotations using the STM32 timestamps. Gravity corrects tilt.
The cube uses a quaternion in a Z-up world. Roll, pitch and yaw are ZYX
Euler readouts, so individual angles can jump near vertical pitch. The
model, angles and angular velocity use the cube axes. The saved bias
and bias labels use the IMU axes, before rotation into cube coordinates.

### Corner mounting

With the IMU face up on a flat PCB, the cube's (+X,+Y,+Z) corner points
straight up. IMU +Z follows the cube diagonal (1,1,1)/√3. The printed
IMU +X arrow points along the edge from cube +X toward +Y, or (−1,1,0)/√2.
The corresponding IMU +Y direction is (−1,−1,2)/√6.

Leave **Mount** at **−150°** for this PCB. This fixed twist around IMU +Z
aligns the edge with the arrow. At 0° the projected cube +X axis would
align with the arrow instead. A custom twist is stored in a separate
`.ini` file beside the calibration. With a level board, the expected cube
roll is 45° and pitch is −35.26°. **Zero yaw** changes only the heading
reference. **Reset view** changes only the camera.

### Balance angle

By default the live value measures how far the (+X,+Y,+Z) corner is from
straight up. A vertical diagonal reads 0°, horizontal reads 90° and inverted
reads 180°. To use the assembled cube's actual balance point instead,
support the cube at that point, hold it still until the display settles
and click **Zero balance** once. The indicator reads 0.0° and shows the
saved offset from the geometric corner. Small fluctuations are normal.

CubeScope saves the current filtered vertical direction in IMU coordinates
in the board's local `.ini` file. It reloads that direction on reconnect or
restart. Clicking **Zero balance** again replaces the old reference. Click
**Reset** beside it to return to the geometric corner. Both controls leave
the 3D pose, gyro bias, mounting twist and yaw alone. Turning about vertical
or pressing **Zero yaw** leaves the balance angle unchanged.

The dot shows the lean of the selected balance axis from above, aligned with the
camera. The two rings mark 5° and 10°. Beyond 10° the dot stays on the rim
and turns amber while the number continues to show the full angle. These
rings are display scales. The viewer measures tilt from the point you select.
It cannot locate the center of mass or determine whether the cube will stay balanced.

Yaw is relative and drifts because this stream has no magnetic heading.
Reconnecting, recalibrating or losing samples restarts the heading.

The 10 Hz stream is for visualization and bench checks. Fast motion can
be missed and linear acceleration can temporarily distort tilt. The app
interpolates the displayed rotation between samples. Calibration stays
on this PC. No firmware settings, motor outputs or raw pytest readings change.

## Run pytest

Open PowerShell in this folder and run `.\run.cmd`. The launcher uses the local
`.venv` and forwards arguments to pytest. You can also run
`.\.venv\Scripts\python.exe -m pytest` directly.

| PowerShell command | What it checks |
| --- | --- |
| `.\run.cmd` | USB identification and serial access only |
| `.\run.cmd offline` | Host parser, sensor limits and backup safeguards with simulated inputs |
| `.\run.cmd --bare` | USB and an explicit NO_DEVICE record from CubeIMU on the MCU alone |
| `.\run.cmd --scan` | Line states, I²C address acknowledgments and ICM-20948 identity |
| `.\run.cmd --imu` | USB and 20 consecutive fresh accelerometer and gyro samples from a stationary IMU |

## Install CubeIMU

Build the firmware first with `wsl -d Ubuntu -- bash firmware/build.sh` from
this folder. This produces `firmware/CubeIMU.bin` and its checksum locally.
Install STM32CubeProgrammer and put `STM32_Programmer_CLI.exe` on PATH.

1. Use the bare Black Pill with USB only. Disconnect the LiPo and motors.
   Close any serial monitor. Check that the MCU is an STM32F411CE.
2. Unplug USB. Hold BOOT0, reconnect USB and keep BOOT0 pressed for three
   seconds. Release BOOT0 and leave the board connected. Do not tap NRST.
   The serial port should disappear. Windows should detect an STM32 bootloader
   with USB ID `0483:DF11`. If the device has a driver error, use the USB DFU
   driver from [ST's CubeProgrammer package](https://www.st.com/en/development-tools/stm32cubeprog.html).
3. To save a backup only, run `.\.venv\Scripts\python.exe firmware\program.py`.
   To back up and replace the current application, run
   `.\.venv\Scripts\python.exe firmware\program.py --flash`.
   The flash command always makes its own backup first. It requires the
   configured serial, device ID `0x431`, 512 KiB of flash, valid reset vectors
   and two identical reads. It saves `original.bin` and its SHA-256 under
   `backups`. These files contain internal flash only. Keep them private.
   If any check fails, inspect the message before retrying. Never remove
   read protection to retrieve a backup. Doing so can erase flash.
4. Wait for the successful readback message. Release BOOT0 and press NRST.
   Run `.\run.cmd --bare`. A silent port fails this test.

For recovery, use CubeProgrammer to write the verified original binary to
`0x08000000` on the same MCU and enable programming verification.

## Connect the IMU

Unplug USB before changing wiring. Keep the LiPo and motors disconnected.
Confirm the breakout accepts 3.3 V power and 3.3 V I²C signals. The bare chip
has a 1.71 to 1.95 V VDDIO supply. The V1.02 PCB pulls both lines to 3.3 V
through 4.7 kΩ resistors. Check the module labels and continuity before applying power.
Check your PCB revision against the actual wiring. A PCB design rule check
cannot detect a conflict between a breakout signal and a Black Pill USB pin.
The following mapping comes from the V1.02 layout and assumes the intended
breakout pin order. Direct wiring can differ.

| PCB | STM32 or net | Breakout |
| --- | --- | --- |
| J7.1 | +3V3 | Supply for a compatible module |
| J7.2 | GND | Ground |
| J7.3 | PB8 | SCL |
| J7.4 | PB7 | SDA |
| J7.7 | AD0 pulled low through R28 | Address select |
| J7.8 | PA11, USB D− | **Leave INT disconnected** |
| J7.9 | nCS pulled high through R27 | I²C selection |
| J7.10 | FSYNC pulled low through R29 | Frame sync |

For a direct four-wire connection, confirm the breakout already has the
required pull-ups and I²C straps. Use the breakout maker's instructions.
If J7.8 is already wired to INT, isolate it before using USB. The firmware
polls the status register. It does not need an interrupt wire.

Reconnect USB and set the board on a stable surface. Run `.\run.cmd --imu`.
The test accepts any stationary orientation. It requires WHO_AM_I `0xEA`,
awake sensors, ±2 g and ±250 °/s settings, 20 consecutive samples within
five seconds, and 50 to 200 ms between samples. It warns if AD0 selects
`0x69` instead of `0x68`. Each acceleration magnitude must be 0.8 to 1.2 g.
Each gyro magnitude must be at most 10 °/s. Both vectors must vary over the window.
These are initial screening limits. This test does not validate calibration,
axis alignment, the magnetometer or the controller.

## Find an unresponsive sensor

Run `.\run.cmd --scan` with only the cube IMU on this bus. After receiving
CubeIMU telemetry, the host sends one `SCAN` line. Firmware pauses sampling,
records PB8 and PB7, releases I²C1, then briefly applies weak internal pulls.
It scans 7-bit addresses 0x08 through 0x77 using open-drain GPIO, with no
payload bytes. A held-low line stops the scan. Only a complete scan proceeds
to hardware I²C reads of register zero at 0x68 and 0x69. Normal sampling
then resumes. The IMU is reinitialized after identification.

| Observation | Next check |
| --- | --- |
| LOW even with weak pull-up | Check for a short to ground or a device holding that line low. |
| LOW with pull-down and HIGH with pull-up | Check continuity to R30 for SCL or R31 for SDA, and their 3.3 V supply. |
| Both stay HIGH, no ACK | Check the actual breakout pin order against J7, module supply, ground, SCL/SDA and nCS. |
| ACK on 0x68 or 0x69, hardware BUSY or TIMEOUT | The GPIO probe reached a responder. Investigate the I²C controller and register transfer. |
| ACK and unexpected ID | Check the breakout part number. Power-cycle the sensor to reset its register bank. |
| ACK and ID 0xEA on the same address | Run `.\run.cmd --imu` to verify live motion data. |

These are digital pin readings at the MCU. They cannot measure the voltage
at the sensor or establish continuity across a solder joint. Disconnect all
power before continuity tests.

## Diagnostic output

CubeIMU listens for the USB DTR signal before probing I²C at 100 kHz.
The hardware modes assert DTR. Only `--scan` sends an application command.
The sketch never initializes a motor, brake or PWM channel. Keep motor power
isolated even during reset and bootloader operation.

The firmware sends decimal CSV lines at about 10 Hz. Each sample contains
`CUBE1,S,seq,ms,address,who,pwr1,pwr2,acc_cfg,gyro_cfg,ax,ay,az,gx,gy,gz`.
Acceleration uses 16384 counts/g and gyro uses 131 counts/(°/s).
Faults use `CUBE1,E,stage,address,detail`. NO_DEVICE means neither address
returned a readable ID. WHO_AM_I reports the unexpected ID in decimal.
After BANK faults or a persistent zero ID, power-cycle both boards together
to restore register bank zero. NOT_READY means no fresh update arrived.
READ reports the register whose transfer failed.

Scan replies use `CUBE1,B,pre,free,down,up,busy,done,bitmap,status,id68,id69,hal68,hal69`.
The first four numbers encode SCL in bit 1 and SDA in bit 0. The ACK map
contains 14 hex-encoded bytes, starting with address 0x08 in the first
byte's least significant bit. A raw ID of -1 means no byte was read.

## Rebuild and simulate

Run the following from this directory with Ubuntu WSL. The build script pins
Arduino CLI 1.5.1 and STM32 core 3.1.0. Its generic F411CE target uses the
internal oscillator, matching the original USB board descriptor. The actual
crystal frequency has not been verified. The simulator compiles the same
sketch with a simulated Wire bus and feeds the output to the Python parser.

```powershell
wsl -d Ubuntu -- bash firmware/build.sh
wsl -d Ubuntu -- bash firmware/sim/check.sh
```

See the [STM32F411 pin functions](https://www.st.com/resource/en/datasheet/stm32f411re.pdf),
[ICM-20948 register map](https://product.tdk.com/system/files/dam/doc/product/sensor/mortion-inertial/imu/data_sheet/ds-000189-icm-20948-v1.5.pdf)
and [CubeProgrammer command reference](https://dev.st.com/stm32cube-docs/prog/2.24.0/en/docs/markup/command_line_prog.html).

## Default USB checks

1. Windows sees exactly one USB serial device with VID/PID `0483:5740` and
   the serial number in `board-serial.txt`. The COM number can change.
2. Python can open that port and perform a timed read. The default check
   accepts silence and prints up to 128 bytes if any arrive.

The default tests run on the PC. The host defaults
to 115200 baud, a one-second timeout, and DTR and RTS deasserted.

## Require a message from firmware

If the firmware periodically prints `READY`, run the following command.
Replace `READY` with a literal string your firmware actually emits.

```powershell
.\run.cmd --expect-text "READY" --listen 5
```

This checks for case-sensitive UTF-8 text after opening the port, within the
timeout and first 65536 bytes. It cannot retrieve a startup banner that was
already sent. Firmware that waits for a command or DTR may stay silent.

## Add a PCB test

Create a file named `tests/test_<feature>.py`. A test that requests the
`board` fixture gets a pySerial connection that closes automatically.
For example, if your firmware emits a periodic self-test result, adapt this
example to the actual message and line ending.

```python
def test_self_check(board):
    result = board.read_until(b"\n", size=256)
    assert result.strip() == b"SELFTEST PASS", result
```

## Troubleshooting

- Close any serial monitor that has the COM port open.
- List ports with `.\.venv\Scripts\python.exe -m serial.tools.list_ports -v`.
- To target a different board with the same VID/PID, use
  `.\run.cmd --usb-serial <serial-number>`. Use `--baud 9600` to change the host rate.
- For an editor, select `.venv\Scripts\python.exe` as the interpreter.

## Rebuild on Windows

After copying the source to a new folder, recreate the environment there
with Python 3.14. Leave the old virtual environment out of the copy.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.cmd
```
