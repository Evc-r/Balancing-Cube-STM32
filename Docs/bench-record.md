# USB bench record

[Project](../README.md) · [Build journal](../JOURNAL.md) · [Setup and test instructions](../Tests/CubeScope/README.md)

**December 23–24, 2026.** This record covers one STM32F411CE Black Pill, one ICM-20948 breakout and the Motor 2 logic path on the triangular cube PCB. USB supplied power during the live checks. The motor and cable continuity checks used no power.

> [!WARNING]
> Keep the battery and all motor cables disconnected for USB tests. The firmware can change pin levels. The dashboard's STOP control releases pins and cannot stop a powered wheel. The function and voltage rating of motor pin 11 remain unresolved.

## Seven-jumper setup

The module sits outside the sockets. The IMU needs the first four connections. The J2 test adds the last three. On the component side with the green terminal at the bottom, J2 is the long row closest to the purple IMU. Count from the left.

| STM32 | PCB connection | Purpose |
|---|---|---|
| 3V3 | 3.3 V rail, J2.20 | Powers the logic on this bench setup |
| GND | Ground, J2.19 | Common measurement reference |
| PB8 | J2.16 to J7.3 | SCL, R30 pull-up |
| PB7 | J2.15 to J7.4 | SDA, R31 pull-up |
| PB13 | J2.2 | Direction logic through R10, Q4 and Q5 |
| PB15 | J2.4 | Shared brake logic through R3 and Q1 |
| PA9 | J2.6 | Pulse output through R17 to J5.1 |

PA8 at J2.5 stays open. J7.8 routes to PA11, which native USB uses for D−. Leave the IMU interrupt isolated. Do not add a 5 V jumper. Unplug USB before changing wiring.

![Component-side layout with J2 pins 2, 4 and 6 highlighted and J5 pin 1 marked](images/j2-j5.png)

The map comes from the V1.02 layout used on the bench. The [checked-in layout](../BALANCING%20CUBEV1.01.kicad_pcb) and files inside [Gerbersv2.zip](../Gerbersv2.zip) carry V1.01 names. Confirm the actual board revision before using the map. The [journal](../JOURNAL.md#integration-findings) records the header mismatch, VBAT repair and zone refill.

## Test results

Run commands from [Tests/CubeScope](../Tests/CubeScope/). The counts below describe specific runs. Several hardware modes include the same USB tests, so adding their counts would overstate coverage.

| Check | Conditions | Recorded result |
|---|---|---|
| `run.cmd offline` | Windows, Python 3.14, simulated inputs | 112 passed after the A9 changes. Earlier checkpoints had 29, 84, 94 and 107 tests. |
| `bash firmware/sim/check.sh` | Ubuntu WSL, C++ simulator with Python replay | Passed. Covers I²C faults, GPIO modes, command rejection, timing rollover, release, disconnect and watchdog. |
| `bash firmware/build.sh` | Arduino CLI 1.5.1, STM32 core 3.1.0, generic F411CE and USB CDC | Built and verified by readback. The A9 image occupied 43,220 bytes. |
| `run.cmd --bare` | Bare STM32 without sensor | 3 passed. An explicit `NO_DEVICE` message is expected here. |
| `run.cmd --scan` | PCB with IMU | 3 passed. 112 addresses probed. Only `0x68` acknowledged. Register zero returned `0xEA`. |
| `run.cmd --imu` | Stationary IMU after A9 update | 3 passed. 20 fresh samples, mean 1.005 g, peak gyro magnitude 3.01 °/s. |
| [Opt-in USB pulse suite](../Tests/CubeScope/bench/test_pulse_usb.py) | Bare PA8, PA9, PB13 and PB15 on the pulse build, before the A9 update | 4 passed. Tested 100 Hz LOW, 500 Hz HIGH, manual stop and missing heartbeat. GPIO readback saw both A9 levels. |
| [J2 check](../JOURNAL.md#2026-12-24-pa9-investigation) | Seven jumpers, no motor, A9 build | 90 of 90 across three startup conditions. No pulses during these checks. |

GitHub Actions runs [offline pytest](../.github/workflows/pytest.yml) and the [firmware build with checksum verification](../.github/workflows/firmware.yml) on push. The simulator and physical tests above ran locally. The [opt-in procedure](../Tests/CubeScope/README.md#motor-2-usb-pulse-dashboard) requires an explicit bare-pin confirmation. Do not run that suite with the J2 control jumpers installed.

## Meter readings and limits

| Location | What the operator observed | What remains unknown |
|---|---|---|
| Bare PA9, PB13, PB15 | Static LOW and HIGH readings agreed with the expected 0 V and 3.3 V. | Pin behavior with a motor driver connected |
| J5.1 speed | DC levels followed PA9 through 220 Ω R17. R18 pulls the line to 3V3 through 10 kΩ. | Pulse waveform at J5.1 |
| J2.4 and J5.3 brake | PB15 logic and the preliminary Q1 check looked correct. | The open collector can float with the motor absent. A defined pull-up test and driver brake behavior remain open. |
| J2.2 and Q4 base | PB13 and the Q4 base check matched expectations. | Q5 needs VBAT for a driven HIGH at J5.4. That stage remains untested. |
| Bare pins during a burst | PA9 averaged 1.65 V. PB13 measured 0 V and 3.3 V for the two direction settings. | Frequency accuracy, duty accuracy and physical spin direction |
| Seven jumpers, idle | PCB 3V3, J5.1 and A9 each read 3.3 V during the PA9 investigation. | Voltage during the original transient |

The operator reported some checks as passing without logging exact numbers. The expected values in the setup guide are targets. The 1.65 V reading agrees with a 50% average on a 3.3 V signal. A frequency counter or oscilloscope is needed to verify timing independently.

## Decoding PA9

The firmware reports three pairs in the order **PA9, PB13, PB15**. The first digit is the digital reading with the internal pull-down selected. The second uses the pull-up. Each settles for 5 ms. A free pin normally follows the pulls and reads `01`. The expected bare-board result is `01 01 01`. With J2 connected the dashboard requires `11 00 00`.

In the nominal circuit, PA9 sees 3.3 V through 10.22 kΩ. With the STM32's typical 40 kΩ internal pull-down, a simple divider predicts about 2.63 V. The specified HIGH threshold at 3.3 V is 2.31 V. The resistor values and actual voltage can vary. See [ST DS10314, Table 53](https://www.st.com/resource/en/datasheet/stm32f411ce.pdf#page=98).

The following lines are transcribed from the bench. The first came before the update. The next two came after programming.

```text
METER CHECK 01 00 00
METER CHECK 11 00 00
METER A9 11111 11111 11111 11111 11111 02010 00000 0
```

The five sample groups cover idle, pull-down, release, pull-up and final idle. Within each group, the samples start immediately and continue at about 0.1, 1, 5 and 50 ms. The final three fields report the five pull selections (`02010`), five input modes (`00000`) and a mismatch flag (`0` means the final digital and register reads agreed). The firmware reads digital states, not voltages. [A9Check](../Tests/CubeScope/README.md#investigate-pa9-01-with-j2-connected) also supports a 15-second weak pull-down for a meter.

## Motor connector

The table compares the PCB with the **candidate** reversed harness mapping. The operator checked the supply and ground groups for continuity. The other rows still require individual confirmation. Wire colors and the net name `M2_HALL` cannot establish signal function.

| J5 contact | PCB net | Candidate motor contact | Evidence or question |
|---|---|---|---|
| 1 | M2_PWM | 12 | Candidate step or frequency input |
| 2 | VBAT | 11 | Supply continuity reported. Voltage tolerance unknown. |
| 3 | MOTOR_BRAKE | 10 | Conflicting controller supply and brake assignments |
| 4 | M2_DIRECTION | 9 | Q5 switches VBAT. Verify driver input voltage limit. |
| 5 | M2_HALL | 8 | Could be status or fault. PA8 remains disconnected. |
| 6, 7 | No PCB connection | 7, 6 | Function unconfirmed |
| 8, 9, 10 | GND | 5, 4, 3 | Ground continuity reported |
| 11, 12 | VBAT | 2, 1 | Supply continuity reported |

Two independent accounts for the Nidec 24H055M020 disagree. One [reverse-engineering report](https://www.reddit.com/r/Motors/comments/1tp2o6o/reverse_nidec_24h055m020_12pin_definition/) assigns brake to 10 and controller supply to 11. An [Arduino Forum investigation](https://forum.arduino.cc/t/nidec-24h055m020-operation-solved-mostly/1429057) assigns 5 V controller power to 10 and brake to 11. Neither establishes this board's revision. A continuity beep only identifies a conductive path.

**Powered testing remains open.** The V1.02 layout routes J9 positive through Q9 to VBAT. D1 spans VBAT and ground. U1 supplies the 5 V rail. The USB tests did not validate the repaired battery path, under-load regulation or motor power. The bench had a multimeter and a 3S LiPo. A current-limited source, confirmed driver pinout and voltage ratings, a secured motor and an independent cutoff are prerequisites for the planned powered test.

## USB commands

[CubeIMU](../Tests/CubeScope/firmware/CubeIMU/CubeIMU.ino) accepts LF-terminated ASCII on USB CDC with DTR asserted. Use one serial client at a time. The host checks the wiring profile before enabling dashboard controls. A raw command bypasses that host check.

| Command family | Behavior |
|---|---|
| `SCAN` | Pauses the IMU stream, scans addresses, reads the identity and resumes sampling. [Frame format](../Tests/CubeScope/README.md#diagnostic-output) |
| `METER ?`, `METER STOP` | Releases active meter outputs and reports OFF. |
| `METER CHECK`, `METER A9`, `METER A9 DOWN` | Input checks, detailed PA9 trace and timed weak pull-down. |
| `METER <pin> <level>` | Drives one of PA9, PB13 or PB15 at 0 or 1 for up to 25 seconds. |
| `PULSE ?` | Checks protocol version. Idle reply is `PULSE READY 1`. |
| `PULSE RUN <Hz> <direction> <seconds>` | TIM1 channel 2 on PA9. Peak 20–500 Hz, 50% duty, PB13 LOW or HIGH (0 or 1), PB15 input, 3–10 seconds. One-second ramps start and end at 20 Hz. |
| `PULSE PING` | Host heartbeat about every 100 ms. Active reply includes elapsed ms, timer setpoint, PB13 level and cumulative PA9 observations. Bit 0 means LOW seen and bit 1 means HIGH seen. |
| `PULSE STOP` | Stops the timer and releases pins. Other termination reasons include DONE, WATCHDOG and ERROR. |

The [pulse logic](../Tests/CubeScope/firmware/CubeIMU/Pulse.h) and [command handler](../Tests/CubeScope/firmware/CubeIMU/Meter.h) suspend IMU sampling during a hold or burst. Loss of DTR releases the pins. The 500 ms heartbeat timeout depends on the firmware loop running. The host and MCU provide no independent emergency power cutoff.
