# STM32F411/ICM-20948 v2 Self-Balancing Cube

[![Offline pytest](https://github.com/Evc-r/Balancing-Cube-STM32/actions/workflows/pytest.yml/badge.svg?branch=main)](https://github.com/Evc-r/Balancing-Cube-STM32/actions/workflows/pytest.yml)
[![STM32F411 firmware build](https://github.com/Evc-r/Balancing-Cube-STM32/actions/workflows/firmware.yml/badge.svg?branch=main)](https://github.com/Evc-r/Balancing-Cube-STM32/actions/workflows/firmware.yml)

Firmware and integration work for a three-axis reaction-wheel balancing cube based on the open-source [remrc/Self-Balancing-Cube](https://github.com/remrc/Self-Balancing-Cube) project.

This version replaces the original ESP32 and MPU6050 with:

- **STM32F411CEU6** microcontroller
- **ICM-20948 v2 breakout** intelligent IMU
- Three **Nidec 24H** reaction-wheel motors with integrated drivers. The feedback interface on the 12-pin version is still under investigation.
- **3S LiPo** power system

> [!WARNING]
> **USB-only diagnostics.** Unplug the LiPo and all motor cables before using the bench firmware. The PCB routes battery voltage to a contact whose function differs between published motor pinouts. STOP releases GPIO pins. It cannot disconnect power or guarantee braking. [See the unresolved pinout](Docs/bench-record.md#motor-connector).

## Bench diagnostics

[Setup and test commands](Tests/CubeScope/README.md) · [Wiring and readings](Docs/bench-record.md) · [Build journal](JOURNAL.md) · [Project plan](PROJECT_PLAN.md)

| Tool | What it does |
|---|---|
| [CubeScope](Tests/CubeScope/README.md#live-orientation-with-cubescope) | Calibrate gyro bias, view the cube in 3D and save the actual corner balance reference. |
| [MotorMeter](Tests/CubeScope/README.md#motor-2-dc-output-checks-on-v102) | Hold a single logic level for up to 25 seconds to measure it with a multimeter. |
| [Motor dashboard](Tests/CubeScope/README.md#motor-2-usb-pulse-dashboard) | Run a 3 to 10 second pulse test on PA9 and select the direction logic level on PB13. |
| [A9Check](Tests/CubeScope/README.md#investigate-pa9-01-with-j2-connected) | Compare idle, weak pull-down, recovery and pull-up readings without driving a motor output. |

![CubeScope displays the tilt from the selected corner alongside the live 3D cube](Docs/images/cubescope.png)

## Project status

**December 24, 2026 · USB bench testing.** The STM32 streams motion data and generates timed pulses on the bare A9 pin. The next measurement is the pulse signal at J5 pin 1 on the unloaded PCB. The motors have not been run and the cube has not balanced under control.

| Area | Current progress |
|---|---|
| Mechanical design / CAD | Complete for the current build |
| Mechanical assembly | Frame and reaction-wheel assembly complete. Final wiring and integration remain. |
| Custom four-layer PCB | Fabricated and tested on USB. The separate V1.02 layout passed DRC after a zone refill. [C8 and revision notes](JOURNAL.md#integration-findings) explain the original four errors. |
| STM32 and IMU | Verified live I²C communication over PB8 (SCL) and PB7 (SDA). The ICM-20948 responded at `0x68` with `WHO_AM_I = 0xEA`. |
| Firmware and testing | 112 offline tests passed locally. The I²C scan and live IMU runs each passed three checks. Four opt-in USB pulse tests passed on the bare control pins. [Test conditions](Docs/bench-record.md#test-results) |
| Motor 2 logic | Measured 1.65 V average on A9 during a burst and 0 V and 3.3 V on B13. The original J2 check passed 90 repeated trials after an intermittent [PA9 failure](JOURNAL.md#2026-12-24-pa9-investigation). Its cause remains open. |
| CubeScope | Live 3D orientation, gyro calibration, corner mounting correction, and a saved custom balance-angle zero are available. |
| Closed-loop balancing | Pending motor and encoder bring-up and controller validation. |

### Hardware notes

- **Resolved VBAT issue.** An unintended VBAT connection could bypass the power-protection stage. The builder corrected it on the assembled PCB.
- **STM32 header spacing.** The module sits outside the mismatched sockets. The [seven-jumper map](Docs/bench-record.md#seven-jumper-setup) covers the tested connection.
- **IMU wiring.** The I²C scan and live telemetry passed after correcting swapped SDA and SCL connections. Leave the IMU interrupt disconnected when using native USB because J7 pin 8 routes to PA11 (USB D−).

### Next milestones

1. Verify the unloaded J5 pulse path. Resolve the exact driver revision, supply pins, permissible voltages and command format.
2. Validate the repaired power path and switching stages with current limiting. Establish a reliable stop before any spin test. Identify the feedback signal.
3. Characterize IMU accuracy and timing, then implement onboard attitude estimation and fault handling.
4. Perform output-limited control tests, then tune vertex balancing.
5. Add edge balancing and usability features after the initial controller is reliable.

### Documentation and project files

The repository includes CAD, KiCad source files, Gerbers, and buildable diagnostic firmware with a simulator, pytest suite, and desktop viewer. See the [CubeScope README](Tests/CubeScope/README.md) for build and setup instructions and the [project media folder](https://drive.google.com/drive/folders/1Wyz73s2HkP9Nr1Q7drfzrUGMNGJb-3j-?usp=drive_link) for project media.

Earlier CAD/PCB work is documented retrospectively without reconstructed work hours. Future sessions should record what changed, evidence, test results, and actual tracked time.

## Controller design targets

The working bench build uses STM32duino with HAL calls. The table describes the planned production controller and its differences from the reference sketch.

| Original design | This design |
|---|---|
| ESP32 Arduino | STM32CubeIDE and STM32 HAL |
| MPU6050 raw accelerometer/gyro | ICM-20948 v2 raw accelerometer/gyro with STM32 attitude estimation |
| Original complementary filter | STM32 complementary/Mahony filter using calibrated ICM-20948 data |
| GPIO encoder interrupts | Timer encoder mode if quadrature outputs are accessible |
| ESP32 LEDC PWM | STM32 timer output matched to the verified driver protocol |
| EEPROM API | Versioned internal Flash record with CRC |
| BluetoothSerial | USB CDC or UART initially |
| 15 ms `millis()` loop | Deterministic 200 Hz hardware-timed loop |

The original three-wheel coordinate transformations and controller concept remain useful, but controller gains, timing, calibration, drivers, and safety behavior must be implemented and tested again.

## Hardware

### Required core components

- STM32F411CEU6 board, typically a Black Pill-style board
- ICM-20948 v2 breakout
- Three Nidec 24H motors with integrated motor electronics and a verified feedback path
- 3S LiPo battery and suitable connector
- Regulated logic supply appropriate for the selected STM32 board and peripherals
- Motor brake, direction, PWM, and encoder wiring
- Battery-voltage divider
- Active buzzer or another fault indicator
- USB-to-UART adapter if USB CDC is not used
- Physical power disconnect

### Items that must be verified before connection

ICM-20948 v2 breakout and STM32 breakout boards vary. Confirm from the actual boards and schematics:

- STM32 board HSE frequency; this project currently assumes 25 MHz
- ICM-20948 v2 regulator and permitted supply voltage
- ICM-20948 v2 logic voltage, pull-ups, level shifters, and interface-selection pins
- Motor encoder output voltage and whether it is push-pull or open-collector
- Need for external encoder pull-ups
- Maximum battery-divider voltage at a fully charged 3S pack
- Ground continuity between logic, IMU, motors, and battery measurement

Do not assume that a module accepting 5 V power also has 5 V-safe signal pins.

## Planned firmware architecture

The architecture, interfaces, safety behavior, and timing values below are targets for the onboard balancing controller. CubeIMU bench diagnostics are working on hardware. Controller timing and balancing still need hardware validation.

```text
ICM-20948 v2 interrupt
    -> SPI or I2C transfer
    -> register/FIFO driver and sample validation
    -> calibrated accelerometer and gyro sample
    -> STM32 attitude estimator
    -> latest timestamped quaternion and angular rate

200 Hz control timer
    -> validate IMU freshness
    -> read three encoder counters
    -> calculate quaternion balance error
    -> determine vertex, edge, fallen, or fault state
    -> run state-feedback controller
    -> mix X/Y/Z corrections into three wheel commands
    -> update PWM, direction, and brake

Background processing
    -> command interface and telemetry
    -> calibration workflow
    -> Flash parameter storage
    -> battery monitoring
    -> diagnostics and fault reporting
```

Serial output, Flash writes, and blocking IMU transfers must never run inside the control interrupt.

## Clock and timing

A 25 MHz external crystal is assumed for the selected board and still needs confirmation; it is not the intended CPU speed. The STM32F411 will be configured through its PLL for a target system clock of **100 MHz**.

Initial timing targets:

| Function | Target |
|---|---:|
| ICM-20948 accelerometer and gyro sampling | 500 Hz initially |
| STM32 attitude estimator | 500 Hz initially |
| Balance controller | 200 Hz initially |
| Motor command | Protocol pending. The original 20 kHz proposal needs driver verification. |
| Maximum accepted IMU age | 15 ms initially |

The final CubeMX clock tree must also produce a valid peripheral clock if USB CDC is enabled.

## ICM-20948 v2 approach

The ICM-20948 is a 9-axis IMU containing a 3-axis gyroscope, 3-axis accelerometer, AK09916 3-axis magnetometer, FIFO, programmable filters, and an embedded DMP. It supports SPI up to 7 MHz or I2C up to 400 kHz. The initial controller will read raw accelerometer and gyroscope data and perform attitude estimation on the STM32.

Initial sensing strategy:

- Gyroscope and accelerometer sampled at 500 Hz
- Configurable digital low-pass filtering
- Startup stationary gyro-bias calibration
- Six-axis complementary or Mahony quaternion estimator on the STM32
- Magnetometer disabled for balancing initially because motor currents can disturb it
- DMP integration deferred until the raw-data controller is validated

The current firmware polls the IMU over I²C. A higher-rate implementation may use SPI or a data-ready interrupt on a separate pin. Keep J7.8 off PA11 while using native USB. Every accepted sample must be timestamped locally, checked for plausibility, and monitored for staleness.

The exact v2 breakout must be inspected for its regulator, level shifting, pull-ups, address selection, and exposed interrupt/chip-select pins. The bare ICM-20948 has lower VDDIO limits than the STM32's 3.3 V logic, so compatibility depends on the breakout circuitry.

## Coordinate frames

All sensor measurements must be transformed into a documented mechanical cube frame before they reach the controller.

The mapping will be bench-tested so that positive physical rotation around cube X, Y, and Z produces positive cube-frame gyro X, Y, and Z respectively. Axis swaps and sign changes will be centralized in one module rather than distributed through the controller.

The wheel numbering, positive rotation direction, encoder sign, and cube-frame force direction will also be documented before closed-loop testing.

## Calibration

The MPU6050 offset procedure will be replaced with two layers: stationary accelerometer/gyro calibration, followed by quaternion reference calibration for the mechanical vertex and edge poses.

The firmware will store:

- Vertex reference quaternion
- Edge reference quaternion
- Sensor-to-cube mapping
- Controller gains
- Battery calibration
- Version, record length, magic value, and CRC32

At runtime the orientation error is calculated from:

```text
q_error = inverse(q_reference) * q_current
```

Calibration will only be accepted when IMU data is fresh, sensor accuracy is acceptable, gyro magnitude is low, and the pose remains stable for a defined interval.

Planned commands:

```text
cal vertex
cal edge
cal status
save
```

An absent, corrupt, or incompatible calibration record must prevent balancing.

## Controller

The controller will retain the reference project's general state-feedback structure while using explicit units:

```text
wheel command =
      angle gain * angle error
    + gyro gain * angular velocity
    + wheel velocity gain * wheel velocity
    + wheel position gain * accumulated wheel position
```

Yaw damping uses vertical-axis gyro and combined wheel motion.

The reference three-wheel transformation will be ported and verified against the actual wheel layout:

```text
m1 = (0.5*x - 0.866*y) / 1.37 + z
m2 = (0.5*x + 0.866*y) / 1.37 + z
m3 = -x / 1.37 + z
```

Original numeric gains will not be copied blindly. The new firmware uses different units, sample timing, sensor latency, encoder scaling, and motor-command scaling.

## Development environment

Planned tools:

- STM32CubeIDE
- STM32CubeMX configuration integrated with CubeIDE
- ST-LINK programmer/debugger
- Git
- Serial terminal
- Multimeter
- Oscilloscope or logic analyzer strongly recommended

The repository will eventually contain the complete CubeIDE project and generated configuration needed for a clean build.

## Planned source layout

```text
Core/Inc/                Public module headers
Core/Src/                Application and driver implementation
Drivers/                 STM32 HAL and device support
Docs/                    Wiring, coordinate frames, calibration, and tuning
Tests/                   Host-side and hardware test support
JOURNAL.md               Retrospective hardware notes and future session logs
PROJECT_PLAN.md          Detailed engineering plan
README.md                 Project overview and bring-up guide
```

## Planned controller bring-up

These are acceptance checks for the eventual powered controller. The [USB test procedure](Tests/CubeScope/README.md) covers the current diagnostic firmware.

### 1. Power and MCU

- Verify every regulated rail without motor output enabled.
- Confirm the STM32 HSE and generated 100 MHz clock.
- Establish UART or USB diagnostics.
- Report firmware version and reset cause at boot.

### 2. Brake and PWM

- Assert brake before PWM initialization.
- Test one motor at a time at a low command limit.
- Verify direction control.
- Measure the real zero-torque PWM polarity.
- Confirm reset and debugger attachment never start a motor.

The reference project uses active-low PWM. Confirm the actual driver interface before choosing a control waveform.

### 3. Encoders

- Configure timer encoder mode where possible.
- Verify both channels of each encoder.
- Test direction, stationary noise, wraparound, and maximum speed.
- Document positive directions and counts per revolution.

### 4. ICM-20948 v2

- Verify WHO_AM_I and configure the register banks, ranges, filters, FIFO, and data-ready interrupt.
- Read calibrated accelerometer and gyro samples continuously.
- Run the STM32 attitude estimator and measure sample interval, age, bias, saturation, and communication errors.
- Verify all cube-frame axes.
- Confirm individual motor operation does not interrupt reports.

### 5. Calibration and storage

- Capture stable vertex and edge references.
- Save a versioned record with CRC.
- Verify save, reboot, load, and corrupt-record behavior.

### 6. Output-limited closed-loop testing

- Use a support or tether.
- Apply a low motor-command limit.
- Verify by hand that every correction opposes the fall.
- Test stale-IMU and excessive-tilt shutdown.

### 7. Vertex tuning

- Tune angle feedback.
- Add gyro damping.
- Add wheel-velocity feedback.
- Add a small wheel-position term to prevent saturation.
- Add yaw damping.

### 8. Edge balancing and refinements

Only after vertex balance is reliable:

- Implement edge state detection and reference
- Tune an independent edge controller
- Add wireless tuning
- Add status LEDs and improved telemetry

## Serial interface

CubeIMU uses [USB CDC diagnostic commands](Docs/bench-record.md#usb-commands). The following commands are planned for the balancing controller.

```text
help
status
faults
imu
encoders
battery
motor <1|2|3> <command>
motor stop
brake <on|off>
cal vertex
cal edge
cal status
save
set <parameter> <value>
get <parameter>
telemetry <on|off>
```

Manual motor commands will only work in a diagnostic state with the balance controller disabled.

## Safety behavior

The firmware must disable motor output if any of these conditions occurs:

- Boot or calibration is in progress
- IMU data is missing, invalid, saturated, or stale
- ICM-20948 v2 identity/configuration check fails or a reset is detected
- Tilt exceeds the allowed range
- Battery voltage is below the safe threshold
- Encoder plausibility fails
- Control-loop overrun occurs
- A NaN or infinity reaches the controller
- A stop command is received

Physical precautions:

- Wear eye protection during powered tests.
- Use a tether or fixture for initial control tests.
- Keep hands, hair, tools, and loose wiring away from the wheels.
- Secure the LiPo and all connectors mechanically.
- Keep an accessible power disconnect.
- Do not charge the LiPo inside the cube.
- Use independent undervoltage and charging protection appropriate for the pack.
- Never write Flash while the cube is balancing.

## Testing and telemetry

The [offline suite](Tests/CubeScope/offline/) covers the diagnostic tools and desktop orientation calculations. The production controller will need tests for the following behaviors.

- Quaternion normalization, inversion, and sign handling
- Reference-orientation error
- Coordinate transformations
- Three-wheel mixing and inverse mixing
- Saturation and accumulated-state limits
- Flash record CRC and version checks
- Fault-state transitions

Runtime telemetry will include:

- Control-loop execution time
- IMU sample age and accuracy
- Quaternion and angle errors
- Gyro values
- Encoder deltas and wheel velocities
- Individual controller terms
- Motor commands before and after saturation
- Battery voltage
- Active state and fault flags

## Definition of the first release

Version `v0.1.0` will require:

- A clean build from documented STM32CubeIDE prerequisites
- Documented pin map and wiring
- Passing motor and encoder diagnostics
- Timestamped and fault-monitored ICM-20948 v2 samples and STM32 attitude estimates
- CRC-protected vertex calibration
- Repeatable vertex balance without wheel-speed saturation
- Reliable stale-IMU, over-tilt, low-battery, and software-fault shutdown
- Documented controller units, gains, calibration, and bring-up procedure

Edge balancing may ship in a later release if it is not reliable enough for `v0.1.0`.

## Contributing and development notes

Until the first hardware bring-up is complete, interface definitions, pin assignments, and controller parameters should be considered provisional.

When making changes:

- Keep hardware access separate from control mathematics.
- State physical units in names or comments.
- Do not mix sensor-frame and cube-frame values.
- Include safe defaults and failure behavior.
- Update documentation whenever pin assignments, coordinate signs, or calibration data change.
- Record test conditions and telemetry when changing controller gains.

## Acknowledgements

- **Evan Chiu ([@Evc-r](https://github.com/Evc-r)) — Main contributor and project lead.** Designed the custom PCB, built the mechanical assembly, and led STM32F411 firmware development and ICM-20948 integration. Developed CubeScope, the USB motor diagnostics and automated testing with pytest and GitHub Actions.
- **Ashwathram Prathap ([@ashwathram-prathap](https://github.com/ashwathram-prathap)) — Code contributor.** Assists Evan with writing and refining the project's code.

This project is derived from and inspired by Remigijus's [Self-Balancing-Cube](https://github.com/remrc/Self-Balancing-Cube). The original repository established the mechanical concept, Nidec motor interface, wheel mixing, balance-control structure, and practical build approach.

This repository is an independent STM32F411/ICM-20948 v2 port and will require new firmware, calibration, validation, and gain tuning.

## License

No license has been selected yet. Until a license file is added, normal copyright restrictions apply to original work in this repository. Any reused or adapted material must continue to comply with its original licensing terms.
