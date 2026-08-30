# Ring Gate 2 - gestures

Status: profile v4 user-accepted candidate — original incomplete-action threshold not met

## Versions

- Firmware: 0.1.0
- Gesture profile: 4 (`experimental_candidate_gate2_not_passed`)
- Sample rate: 208 Hz
- Board: Seeed Studio XIAO nRF54L15 Sense

## Required dataset

- At least 60 tuning trials per gesture across light, medium, and heavy intensity.
- At least 30 held-out validation trials per gesture.
- Touch/no-action, partial, continuous, and similar-motion interference samples.
- At least 15 minutes of normal dancing negative data.

## Acceptance thresholds

- Overall held-out accuracy >= 92%.
- Recall for every gesture >= 88%.
- Incomplete touch-action rejection >= 98%.
- Zero no-touch triggers during 30 minutes of dancing.
- Local result latency P95 <= 50 ms.

## Current measured results

The dataset now contains 335 tuning trials and 198 held-out validation trials,
all from performer P01. Results on the validation split are:

| Classifier | Overall accuracy | Unknown rejection | Gesture recall summary |
| --- | ---: | ---: | --- |
| Deployed firmware heuristic v1 | 25.6% | 15.8% | punch 10%, flick 100%, swipe 0%, roll 0% |
| Offline nearest-centroid v2 | 50.0% | 57.9% | punch 10%, flick 26.5%, swipe 72.2%, roll 80% |
| Directional prototype v3 | 93.3% | 83.3% | punch 93.3%, flick 100%, swipe 100%, roll 93.3% |
| Directional multi-prototype v4 (expanded validation) | 93.4% | 89.6% | punch 91.4%, flick 97.4%, swipe 95.1%, roll 94.3% |

Profile v4 adds 36 natural-motion tuning trials and 20 independent validation
trials. The main change is a second `flick_up` prototype plus a 475 ms complete
flick duration gate. On the new natural-motion validation subset, `flick_up`
recall improved from 40% with v3 to 100% with v4. Its Q10 fixed-point replay
matches the floating-point aggregate results exactly. It must not be described
as having passed the original Gate 2 acceptance criteria because 89.6%
incomplete-action rejection is still below the specified 98% target.

Evidence:

- `profiles/gesture_profile_v3.json`
- `docs/test-results/gate2-validation-directional-prototype-v3.json`
- `docs/test-results/gate2-validation-directional-prototype-v3-fixed.json`
- `profiles/gesture_profile_v4.json`
- `docs/test-results/gate2-validation-directional-prototype-v4.json`
- `docs/test-results/gate2-validation-directional-prototype-v4-fixed.json`

The Gate 5 image containing profile v3 was built and flashed to probe
`33F15593` on 2026-08-30. Later RK testing successfully classified `flick_up`
and `punch_forward` and completed their USB audio/ACK loops, but also exposed an
IMU data-ready trigger stall that caused later releases to have `samples=0`.
The trigger-thread/re-arm fix was then built and flashed. Post-fix diagnostics
recorded three matched USER press/release pairs, successful per-press re-arms,
continuous IMU sampling, and zero IMU/re-arm failures. See
`docs/test-results/ring-imu-trigger-recovery-2026-08-30.md`.

The profile v4 Gate 5 image was then built and flashed to the same probe.
Windows live observation captured `classified gesture=flick_up ... profile=v4`
for a natural flick. Three USER press/release pairs were registered. The IMU
watchdog recovered one trigger stall (`stall_recoveries=1`) with
`rearm_failures=0`, after which the sample counter continued increasing.

The current data still covers only one performer. More performers, wearing
orientations, intensities, and dancing/interference negatives are still needed.

## Build and bring-up evidence

Build command (verified on Windows 11 with NCS 3.4.0):

```powershell
west build -b xiao_nrf54l15/nrf54l15/cpuapp `
  D:\work\harbeat\firmware\flow-ring `
  -d D:\work\harbeat\build\flow-ring-gate2 --pristine -- `
  '-DEXTRA_CONF_FILE=boards/data_collection.conf'
```

Result:

```text
FLASH: 254304 B / 1524 KB (16.30%)
RAM:    51570 B / 256 KB (19.67%)
```

Startup result:

```text
imu_sampler: ready device=lsm6ds3tr-c@6a odr_hz=208 trigger=data_ready
raw_imu_capture: ready schema=1 max_samples=256 sample_rate_hz=208
flow_ring: Gate 2 running: state_machine=on ring_ble=v1 simulation=0 raw_imu=1
```

The initial collection timeout did not add an empty or synthetic trial. Later
continuous collection completed successfully for all four gestures and the
negative classes. One side-swipe validation capture was explicitly discarded
at the operator's request; its manifest entry is marked `excluded=true` and
`dataset_split=excluded`, so it is not included in the 198-trial result.

## Failed items and retest status

| Item | Result | Retest / next action |
| --- | --- | --- |
| First collection produced no completed window | No dataset row added | Continuous multi-trial collection subsequently worked |
| Natural `flick_up` frequently missed with v3 | 40% recall on the new natural subset | v4 reached 100% on the same independent subset |
| Incomplete-action rejection | 89.6%, below 98% | Add partial-motion and dance negatives from more performers, then hold out a new validation split |
| 30-minute no-touch dance test | Not run | Required before strict Gate 2 acceptance |
| Local classifier result P95 | Not instrumented | Add release-to-result timestamps and report P50/P95 |

## Gate decision

The v4 classifier is suitable for continued integration and was accepted by
the project owner as the current candidate. Strict Gate 2 remains **PARTIAL**:
overall accuracy and all four gesture recalls pass, while the rejection,
multi-performer, no-touch dance, and latency requirements remain open.
