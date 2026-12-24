# Build journal

**Latest result, December 24, 2026.** The STM32 passed the original J2 wiring check after an intermittent PA9 failure. The cause remains open. Motor power stayed disconnected.

[USB and IMU](#2026-12-23-usb-and-imu) · [CubeScope](#2026-12-23-cubescope) · [Motor 2](#2026-12-24-motor-2) · [PA9 investigation](#2026-12-24-pa9-investigation) · [Bench record](Docs/bench-record.md)

These entries draw on bench notes, saved test output and operator readings. Dates follow the local test logs. No hours were tracked. The first two entries cover earlier work without verified session dates.

## Retrospective — Mechanical design and assembly

### Work completed

- Completed the CAD for the current reaction-wheel cube.
- Built the 3D-printed frame and assembled the mechanical system.
- The design uses three Nidec 24H reaction-wheel motors.

### Current outcome

The mechanical build is ready to move into electrical integration and firmware development. Final wire routing, strain relief, and powered validation remain part of integration.

### Evidence to add

- STEP and STL exports.
- Assembly and motor-mount screenshots.
- Photos of the printed parts and assembled cube.

The [Main Frame directory](Main%20Frame/) now contains the SolidWorks assemblies and parts. See also the [project media folder](https://drive.google.com/drive/folders/1Wyz73s2HkP9Nr1Q7drfzrUGMNGJb-3j-?usp=drive_link).

**Time:** not recorded; retrospective entry.

## Retrospective — Custom PCB design and integration issues

### Work completed

- Completed the first custom four-layer PCB design and sent it for fabrication.
- Identified issues that need to be addressed during hardware integration.

### Integration findings

| Issue | What changed | Remaining evidence |
|---|---|---|
| An unintended VBAT path could bypass protection | Evan corrected the connection on the assembled PCB. This repair is resolved. | Record the physical repair and verify the protection stage under controlled power. |
| Header rows did not match the STM32 module | The Black Pill sits outside the sockets with jumper wires. | Final mounting and strain relief |
| Intended J7 connector unavailable | The IMU communicates through the PCB. The USB setup leaves INT isolated because J7.8 shares PA11 with USB D−. | Permanent connector arrangement and strain relief |

The repository contains V1.01 design files. We traced the bench wiring against a separate V1.02 layout. KiCad 10.0.5 flagged four clearance and hole-clearance errors at C8 against the saved inner layers. Refilling copper zones for the check yielded zero violations and zero unconnected items. That result applies to the refilled layout. The copper in the manufactured board still needs comparison with the actual fabrication files.

## 2026-12-23 USB and IMU

**Goal.** Get a reproducible sensor reading over USB before integrating motors.

1. Set up a Windows Python environment with pytest and pySerial. Built CubeIMU with Arduino CLI and the STM32 core under Ubuntu WSL. The programming tool checks the target, reads all 512 KiB twice, compares the reads and saves a private backup before programming. A separate readback checks the new image.
2. Early hardware tests could not find the expected USB serial device, even after a reconnect. The 29 offline tests at that stage still passed. We separated USB enumeration from sensor detection.
3. Repeated the checks on the bare STM32, with only 3V3 and GND to the breakout, then with SCL added. The USB checks held up. The expected `NO_DEVICE` message established that the firmware was alive.
4. With SDA connected, two IMU runs each passed the two USB checks and failed the sensor check. A stream capture contained 18 `NO_DEVICE` records. The first request for `SCAN` also timed out because the installed image lacked the new command.
5. Installed the scanner. It released I²C1, checked both lines, then probed 112 addresses. Both lines stayed HIGH under weak pull-downs. Five repeat scans found no responder. The hardware reads at `0x68` and `0x69` both returned NACK.
6. Swapped the crossed SDA and SCL jumpers. Two scans then found `0x68` with `WHO_AM_I = 0xEA`. The IMU test collected 20 fresh samples with mean acceleration 1.007 g and peak angular speed 2.66 °/s. Both suites passed three checks each.

**What mattered.** A bus can idle HIGH with the clock and data wires crossed. Checking an address and the identity register distinguished a working IMU from two healthy-looking pull-ups.

## 2026-12-23 CubeScope

Collected a stationary gyro calibration and displayed live orientation from the 10 Hz USB stream. The first rendering put a face upward when the triangular PCB was flat. The actual mount spans a corner. We mapped the sensor normal to the cube's (+X, +Y, +Z) diagonal and set the twist from the printed +X arrow pointing from the +X side toward +Y. The corrected view puts one corner straight up.

Added the balance angle, a lean indicator and **Zero balance** to save the measured balance pose locally. The geometric corner remains available through **Reset**. Zeroing yaw changes heading independently. The PC estimates orientation and yaw can drift. The display does not demonstrate closed-loop balance.

![CubeScope showing the corrected corner mount, balance angle and live angular rates](Docs/images/cubescope.png)

The [initial diagnostic commit](https://github.com/Evc-r/Balancing-Cube-STM32/commit/a0106471053e0d54b08dcce9c55df4d249f65575) brought firmware, tests and the viewer together. The offline suite reached 84 tests. Separate GitHub Actions badges now report the Windows pytest run and Ubuntu firmware build. Neither job connects to a physical STM32.

## 2026-12-24 Motor 2

**Goal.** Verify the logic signals with a multimeter while the LiPo and all motors stayed unplugged.

- Traced J2 and J5 against the V1.02 layout and separated the STM32 header test from the PCB test. The first firmware returned one combined fault from its 100 µs pull check. It repeated before any output was driven. A revised image reported each pin separately and allowed 5 ms to settle. All 22 bare-pin checks passed. The change did not isolate the original cause.
- MotorMeter held one logic level for 25 seconds. Evan reported that LOW and HIGH looked correct on A9, B13 and B15. With the jumpers installed, the J5 speed signal, brake input and direction input checks also looked correct. Q4's base behaved as expected. The [bench record](Docs/bench-record.md) distinguishes the measured values from the unloaded outputs that still need verification.
- The motor connector had a printed 1 and 12. Wire colors did not reliably identify their functions. Unpowered checks on the motor and the harness agreed with the expected supply and ground groups. Published accounts disagreed about motor pins 10 and 11, so the motor stayed disconnected.
- Added a USB pulse dashboard. A disconnected display turned out to be the STM32 in DFU mode. We checked the installed image and started it without reflashing. USB serial returned and the pin check passed.
- The first A9 reading was 3.3 V. A repeat during the active burst gave 1.65 V. B13 read 0 V and 3.3 V with the two direction settings. These were bare-pin measurements. The dashboard plots timer settings, and the meter checks average voltage. Neither measures RPM.
- A hidden-window test did not receive Esc. The focused dashboard stopped the burst on Esc. An early watchdog test read an extra heartbeat reply queued at startup. We scheduled the first ping relative to the start acknowledgement and reran the test. All four opt-in bare-pin tests passed. The host received the watchdog reply about 0.48 s after the start reply.

![Motor 2 dashboard during the six-second USB test with a 100 Hz plateau](Docs/images/pulse-bench.png)

## 2026-12-24 PA9 investigation

**Symptom.** Connecting the three J2 motor jumpers for a pulse check produced `Unexpected pull readings on PA9 (01)`. The dashboard blocked the burst. We had already seen the A9 pin switch during a bare-board test.

| Step | Evidence | Decision |
|---|---|---|
| Reseat A9 | All 10 checks returned `01 00 00`. The IMU still streamed. | Check the speed path independently of I²C. |
| Measure the path with power off | Evan reported that continuity to J2.6, the R17 path and the R18 pull-up matched expectations. | Avoid assuming a loose jumper from `01` alone. |
| Bypass the UI | Ten direct requests and ten after the dashboard handshake all returned `01 00 00`. | The STM32 reported the mismatch. The UI decoded it correctly. |
| Check idle voltage | PCB 3V3, J5.1 and A9 each measured 3.3 V. | Idle voltage did not tell us what happened during the 5 ms pull-down. |
| Check software | The simulator distinguished forced HIGH, floating and forced LOW. The existing check gave no idle reading. | Add a separate input-only trace and keep the original acceptance rule. |
| Flash after a verified backup | No jumper changes were reported. The new trace read HIGH throughout. The GPIO configuration and input register checks agreed. A9 also read HIGH at the end of a 15 s weak pull-down. | Repeat the original check across startup paths. |

| Startup path | Passing checks | Reply |
|---|---:|---|
| Start after programming | 30 of 30 | `11 00 00` |
| NRST only | 30 of 30 | `11 00 00` |
| USB disconnected and reconnected normally | 30 of 30 | `11 00 00` |

**Result.** The symptom cleared. The cause remains unresolved. The update and reset happened together, so the evidence cannot show that a firmware change fixed the electrical condition. The new trace did not observe the original failure. If it recurs, capture the trace and the loaded A9 voltage **before** touching the wiring or resetting.

**Next measurement.** Check J5.1 during the unloaded USB pulse burst. The last run ended with the pins released. No powered motor, speed feedback or balance test was completed.

## Template for future sessions

Copy the template below for each real session. Use the actual date and tracked duration; if time was not tracked, say so. Include failures and measurements as well as successful results. Record screen-based work and physical-work evidence as appropriate.

```markdown
## YYYY-MM-DD — Session title

**Time:** actual tracked duration, or "not tracked"
**Evidence:** recording, screenshots, photos, logs, or commit link

### Goal
What I intended to accomplish.

### Work and observations
What I changed, what happened, and what I measured.

### Problems and decisions
What failed, what I investigated, and why I chose the next approach.

### Result
What is now working, with evidence; what is still unverified.

### Next step
The next concrete task.
```
