# Flow Ring V0.1

Flow Ring uses a Seeed Studio XIAO nRF54L15 Sense to classify four
button-bounded dance gestures locally and send the result to an RK3588 audio
gateway.

## Current state

- NCS 3.4.0 / Zephyr firmware for `xiao_nrf54l15/nrf54l15/cpuapp`.
- LSM6DS3TR-C sampling at approximately 208 Hz.
- Profile v5 Q10 directional multi-prototype classifier with punch and
  wrist-roll completeness gates.
- Existing 198-trial validation regression: 95.5% overall; all gesture recalls
  above 91%; unknown rejection 100%. Because this set was inspected while
  selecting the v5 rule family, a fresh sealed validation split is still
  required for the strict 98% Gate 2 claim.
- USB staging loop demonstrated on RK for all four gestures.
- Secure bonded BLE event/ACK loop demonstrated with the RK gateway.
- A separate `firmware/flowring_safe_bringup/` image provides a radio-free
  first-board test for the custom nRF54L15-QFAA PCB; its 2026-09-10 hardware
  run passed SWD, RRAM execution, RTT, CPU/RAM/timer, and IMU checks.

USER button and board LED currently stand in for touch and haptic hardware.
The USB audio loop must run on the RK, never on the Windows build computer.

## Layout

```text
boards/             build overlays and extra configurations
include/, src/      ring firmware
tests/              Zephyr suites and Linux host replay gate
tools/ring-data/    collection, training, replay, and tuning tools
data/ring-gestures/ captured P01 tuning/validation data
profiles/           classifier profiles v1-v5
firmware/           isolated custom-PCB bring-up images
docs/test-results/  Gate reports and machine-readable replay results
```

The complete status and next actions are in
[PROJECT-HANDOFF-2026-08-29.md](docs/PROJECT-HANDOFF-2026-08-29.md). The
approved hardware and protocol requirements remain in the design documents in
`docs/`.

## Host test

On Linux with Python 3.12:

```sh
tests/host/run.sh
```

This compiles the Python utilities and replays the independent validation
dataset in floating-point and Q10 modes. Hardware Zephyr suites and RK physical
tests are documented separately; CI does not pretend to execute them.
