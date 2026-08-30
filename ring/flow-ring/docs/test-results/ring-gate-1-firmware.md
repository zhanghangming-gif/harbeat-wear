# Ring Gate 1 — firmware skeleton and board bring-up

Date: 2026-08-30

Status: **PASS for the development-firmware scope**

## Implemented

- USER-button press/release debounce and the `idle`, `armed`, and
  `event_pending` application states.
- LSM6DS3TR-C/LSM6DSL-compatible IMU sampling at approximately 208 Hz.
- Battery ADC reading and estimated percentage reporting.
- Board LED feedback used as the temporary haptic implementation.
- Ring event protocol, BLE service structure, USB staging event transport, and
  structured ACK parsing with matching `event_id`.
- Diagnostics for sampling, missed samples, timestamp regressions, trigger
  re-arms, stall recoveries, and re-arm failures.

## Build and flash

```powershell
Set-Location D:\ncs\v3.4.0
west build -b xiao_nrf54l15/nrf54l15/cpuapp `
  D:\work\harbeat\firmware\flow-ring `
  -d D:\work\harbeat\build\flow-ring-gate5-usb --pristine -- `
  '-DEXTRA_CONF_FILE=boards/gate5_usb.conf'
```

Result:

```text
FLASH 258928 B / 1524 KB (16.59%)
RAM    59194 B / 256 KB (22.58%)
```

## Physical-board tests

All suites were built, flashed, and observed on the XIAO nRF54L15 Sense:

| Suite | Result | Cases |
| --- | --- | ---: |
| `usb_ack` | PASS | 5/5 |
| `app_state` | PASS | 6/6 |
| `ring_protocol` | PASS | 4/4 |
| Total | **PASS** | **15/15** |

Detailed output is recorded in
`docs/test-results/ring-firmware-tests-2026-08-30.md`.

## Hardware observations

- IMU initialized as `lsm6ds3tr-c@6a` and samples advanced at about 200 Hz.
- `imu_failures=0`, `imu_missed=0`, and `ts_regressions=0` during the observed
  runs.
- Battery telemetry reported about 4.03 V / 81% during integration. This is a
  functional ADC observation, not a calibrated battery-life result.
- LED meanings in the current staging firmware are: one pulse on arm, one
  success pulse after accepted ACK, two pulses for classifier rejection, and
  three pulses for timeout/transport failure.

## Failures fixed and retested

1. IMU initialization originally failed because its shared power rail was not
   enabled in the Gate 5 build. Adding `gate2_imu_power.c` to that build fixed
   initialization.
2. Repeated RK actions exposed a data-ready trigger stall and subsequent
   `samples=0`. The driver now uses its own trigger thread, re-arms on each USER
   press, and has a 500 ms watchdog. Sampling continued after a real recovery
   with `stall_recoveries=1` and `rearm_failures=0`.
3. The first protocol test assumed one CBOR byte representation. It was changed
   to decode and verify the required fields semantically; the corrected suite
   passed.

## Scope note

The BLE service is implemented in firmware, but BLE radio interoperability and
the RK BLE transport are Gate 3 work. They are not included in this Gate 1
pass and remain unverified until the Bluetooth adapter arrives.
