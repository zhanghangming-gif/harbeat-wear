# Flow Ring V0.1

Flow Ring uses a Seeed Studio XIAO nRF54L15 Sense to classify four
button-bounded dance gestures locally and send the result to an RK3588 audio
gateway.

## Current state

- NCS 3.4.0 / Zephyr firmware for `xiao_nrf54l15/nrf54l15/cpuapp`.
- LSM6DS3TR-C sampling at approximately 208 Hz.
- Profile v4 Q10 directional multi-prototype classifier.
- 198-trial held-out result: 93.4% overall; all gesture recalls above 91%;
  unknown rejection 89.6%, still below the 98% strict Gate 2 target.
- USB staging loop demonstrated on RK for all four gestures.
- Formal BLE validation pending until the RK Bluetooth adapter arrives.

USER button and board LED currently stand in for touch and haptic hardware.
The USB audio loop must run on the RK, never on the Windows build computer.

## Layout

```text
boards/             build overlays and extra configurations
include/, src/      ring firmware
tests/              Zephyr suites and Linux host replay gate
tools/ring-data/    collection, training, replay, and tuning tools
data/ring-gestures/ captured P01 tuning/validation data
profiles/           classifier profiles v1-v4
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
