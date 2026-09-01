# Ring recognition and BLE latency verification — 2026-09-01

## Scope

- Hardware: XIAO nRF54L15 ring connected to the Windows development host.
- Central: RK3588 gateway over the existing bonded BLE link.
- Gesture profile: v5.
- Audio bank: `dj` through the RK external 3.5 mm speaker path.
- Firmware build: `xiao_nrf54l15/nrf54l15/cpuapp` with
  `boards/ble_live.conf`.

## Changes under test

1. Release classification debounce was reduced from a fixed 150 ms to 15 ms.
   The original 150 ms release-to-next-press rearm protection remains in
   effect, and a press that begins during the lockout is recovered after the
   lockout instead of being lost.
2. Gesture peak feature extraction now retains squared peaks during the sample
   scan and performs two integer square roots after the scan. Because square
   root is monotonic, this preserves the v5 feature values while eliminating
   two integer square roots per IMU sample.
3. The BLE peripheral preference changed from 30–50 ms to 15–20 ms, with
   peripheral latency 0 and a 4 s supervision timeout.
4. Firmware logs now expose classification, release-to-result,
   release-to-indication, and actual connection-parameter timing.

## Results

The firmware was built and flashed without erasing settings. The existing bond
survived, advertising resumed after a forced disconnect, and the RK gateway
reconnected automatically.

The connection established with these actual parameters:

| Parameter | Measured value |
| --- | ---: |
| Connection interval | 18.75 ms |
| Peripheral latency | 0 |
| Supervision timeout | 4000 ms |

Fifteen accepted physical gestures were observed end to end. The first twelve
contained three accepted examples of each v5 gesture class. Percentiles use the
nearest-rank method.

| Metric | N | Min | P50 | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Classifier execution | 15 | 0.634 ms | 0.745 ms | 0.891 ms | 0.891 ms |
| Raw release edge to classification result | 15 | 15.741 ms | 15.850 ms | 15.995 ms | 15.995 ms |
| Raw release edge to BLE indication queued | 15 | 16.151 ms | 16.263 ms | 16.418 ms | 16.418 ms |
| RK receipt to audio dispatch | 15 | 1.970 ms | 2.269 ms | 2.821 ms | 2.821 ms |

The previous release path intentionally waited 150 ms before classification.
The new release-to-indication P95 is 16.418 ms, reducing this firmware-side
portion by approximately 134 ms while preserving the 150 ms rearm rule.

All 15 indications were accepted by the gateway. The four mapped effects were
observed in gateway logs: `scratch`, `whoosh`, `bass_drop`, and `spinback`.

During the full unlabeled observation window there were 28 releases: 15 were
accepted and 13 rejected. This window included short/partial attempts and was
not collected as a labeled recognition-accuracy test, so it must not be used as
an accuracy score. It does show that rejection continues to operate after the
latency changes.

## Regression checks

- Clean nRF Connect SDK v3.4.0 build: PASS.
- Physical flash and boot: PASS.
- Existing bond preserved and automatic reconnect: PASS.
- v5 host replay: 198 trials, 95.5% accuracy, 100% unknown rejection: PASS.
- v5 floating-point/Q10 prediction match: PASS.
- Four gesture classes delivered to the RK gateway and audio dispatcher: PASS.

## Remaining measurement limitation

This verification measures firmware timestamps and the gateway's software audio
dispatch time. It does not measure acoustic speaker onset. A synchronized GPIO
or electrical marker plus microphone/line capture is still required for a
formal physical release-to-sound P95 result.
