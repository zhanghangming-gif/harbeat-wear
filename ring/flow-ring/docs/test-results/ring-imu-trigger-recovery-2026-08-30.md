# Ring IMU trigger recovery - 2026-08-30

Status: fixed, flashed, and minimally verified on hardware

## Symptom

During repeated Gate 5 use on RK, the first gestures could classify normally,
then later releases produced `gesture rejected samples=0`. Button press/release
events continued, while the IMU sample counter stopped advancing. This was an
IMU data-ready trigger stall, not a USB ACK timeout or classifier rejection.

## Fix

- Use the LSM6DSL driver's own trigger thread instead of the shared global
  workqueue.
- Re-arm the IMU data-ready trigger on every USER press before capture.
- Check sampling progress every 500 ms and re-arm automatically if the sample
  counter stops.
- Expose `trigger_rearms`, `stall_recoveries`, and `rearm_failures` in the
  diagnostic health line.

## Build and flash

The Gate 5 USB image built successfully and was flashed through CMSIS-DAP probe
`33F15593` on 2026-08-30.

```text
FLASH 258840 B / 1524 KB (16.59%)
RAM    59194 B / 256 KB (22.58%)
pyOCD exit_code=0
```

## Minimal hardware verification

With the ring connected to Windows for build/flash/serial observation only:

- `imu_samples` advanced from 2009 to 5020 over 15 seconds, then continued to
  26098 without a stall (about 200 samples/s).
- Three USER presses and releases were recorded.
- `trigger_rearms` advanced from 1 at initialization to 4 after those presses.
- `imu_failures=0`, `imu_missed=0`, `ts_regressions=0`, and
  `rearm_failures=0` throughout the observation.
- `stall_recoveries=0`, which is expected because no stall occurred after the
  fixed firmware was flashed.

This verification establishes continuous IMU sampling and successful
per-gesture trigger re-arming. The USB event/audio/ACK closed loop remains an RK
test and was not run on Windows.

## Later RK follow-up

During subsequent RK use with profile v4, the watchdog encountered and
recovered one real trigger stall: `stall_recoveries=1` and
`rearm_failures=0`. The sample counter continued increasing and later actions
classified normally. This provides direct recovery-path evidence in addition
to the initial no-stall Windows observation.
