# Gate 1A hardware bring-up

Target: Seeed Studio XIAO nRF54L15 Sense, NCS 3.4.0.

## Build

Run from an nRF Connect SDK 3.4.0 terminal. Set the working directory to the E: drive first; Windows `west` cannot calculate a relative path when its working directory is on D: and the application is on E:.

```powershell
Set-Location E:\work\harbeat

west build -b xiao_nrf54l15/nrf54l15/cpuapp `
  E:\work\harbeat\firmware\flow-ring `
  -d E:\work\harbeat\build\flow-ring-dev `
  --pristine -- -DEXTRA_CONF_FILE=boards/development.conf

west flash -d E:\work\harbeat\build\flow-ring-dev
```

If the serial port remains silent after flashing, unplug and reconnect USB once to ensure the CPU is no longer held by the debug probe.

## Gate 1A checks

1. Flash the firmware and open the CMSIS-DAP serial port at 115200 baud.
2. Confirm the versioned boot line identifies firmware `0.1.0` and schema `1`.
3. Confirm board IO, battery ADC, and the LSM6DS3TR-C report ready.
4. Confirm the IMU ready line reports `odr_hz=208` and `trigger=data_ready`. Record the measured data-ready sample rate from consecutive health lines; on the current board it is about 200.5 Hz. Require no read failures, queued-trigger overruns, or timestamp regressions during an uninterrupted run.
5. Press and hold USER. After 40 ms, the log reports one `touch active` event and the LED flashes once.
6. Release USER. After 150 ms, the log reports one `touch released` event.
7. Confirm the battery ADC interface returns raw, divider, and 2x battery millivolt values. A USB-only board may report a value that is not a meaningful battery voltage.

This gate intentionally does not include the app state machine, gesture thresholds, or BLE protocol. Those start in Gate 1B.
