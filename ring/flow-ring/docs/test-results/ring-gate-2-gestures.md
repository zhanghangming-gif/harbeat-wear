# Ring Gate 2 - gestures

Status: profile v5 candidate — existing validation regression passes, independent retest pending

## Versions

- Firmware: 0.1.0
- Gesture profile: 5 (`experimental_candidate_gate2_not_passed`)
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
| Directional multi-prototype v5 (regression observation) | 95.5% | 100% | punch 91.4%, flick 97.4%, swipe 95.1%, roll 91.4% |

Profile v4 adds 36 natural-motion tuning trials and 20 independent validation
trials. The main change is a second `flick_up` prototype plus a 475 ms complete
flick duration gate. On the new natural-motion validation subset, `flick_up`
recall improved from 40% with v3 to 100% with v4. Its Q10 fixed-point replay
matches the floating-point aggregate results exactly. It must not be described
as having passed the original Gate 2 acceptance criteria because 89.6%
incomplete-action rejection is still below the specified 98% target.

Profile v5 keeps the v4 prototypes and adds three tuning-derived completeness
checks: a punch must last at least 396 ms, its signed X-axis rotation must not
exceed 15 degrees, and a wrist roll must reach 2040 mg linear impact. On the
335-trial tuning split, unknown rejection improves from 74.5% to 89.4%, while
punch and wrist-roll recall remain 90.1% and 92.6%. On the previously held-out
198-trial validation split, all 48 unknown trials are rejected, overall
accuracy is 95.5%, and every gesture recall remains above 91%. Floating-point
and Q10 aggregate results match exactly.

The validation split was inspected while selecting the v5 rule family, so its
100% result is a regression observation, not an independent claim that the 98%
acceptance threshold has been achieved. A fresh, sealed validation split with
more partial actions and performers is required for strict acceptance.

Profile v6 was then run as a genuinely sealed experiment on 2026-08-31. Before
opening its validation rows, 80 tuning captures were used to freeze the model
and 40 validation captures were hashed and committed. The model adds complete
flick/swipe prototypes, a flick completeness prototype gate, and a swipe gate
using the final 20% acceleration-energy share.

On the sealed 40-trial set, complete flick and swipe recall were both 10/10,
but only 15/20 incomplete actions were rejected (75%). Four partial flicks and
one partial swipe were false accepts. Across all 238 validation trials, overall
accuracy was 89.9%, unknown rejection 86.8%, and punch/flick recall fell below
88%. Float and Q10 aggregates match. Profile v6 therefore **failed** Gate 2,
was not deployed, and profile v5 remains the selected BLE-live profile. The
ring was restored to v5 and reconnected to the bonded RK gateway.

Evidence:

- `profiles/gesture_profile_v3.json`
- `docs/test-results/gate2-validation-directional-prototype-v3.json`
- `docs/test-results/gate2-validation-directional-prototype-v3-fixed.json`
- `profiles/gesture_profile_v4.json`
- `docs/test-results/gate2-validation-directional-prototype-v4.json`
- `docs/test-results/gate2-validation-directional-prototype-v4-fixed.json`
- `profiles/gesture_profile_v5.json`
- `docs/test-results/gate2-tuning-directional-prototype-v5.json`
- `docs/test-results/gate2-tuning-directional-prototype-v5-fixed.json`
- `docs/test-results/gate2-validation-directional-prototype-v5.json`
- `docs/test-results/gate2-validation-directional-prototype-v5-fixed.json`
- `profiles/gesture_profile_v6.json`
- `docs/test-results/gate2-v6-sealed-validation.sha256`
- `docs/test-results/gate2-validation-v6-sealed.json`
- `docs/test-results/gate2-validation-v6-sealed-fixed.json`
- `docs/test-results/gate2-validation-directional-prototype-v6.json`
- `docs/test-results/gate2-validation-directional-prototype-v6-fixed.json`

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

The profile v5 BLE-live image was built and flashed to probe `33F15593` on
2026-08-31 without a chip erase. The RK gateway then reconnected to the
existing bonded identity with `paired=True`; BlueZ reported the ring connected
and battery telemetry at 81%. This proves deployment and BLE reconnection, but
live complete/partial gesture trials for v5 are still required.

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
| Incomplete-action rejection | v5 tuning 89.4%; existing validation regression 100% | Capture partial-motion negatives from more performers, then evaluate once on a fresh sealed validation split |
| 30-minute no-touch dance test | Not run | Required before strict Gate 2 acceptance |
| Local classifier result P95 | Not instrumented | Add release-to-result timestamps and report P50/P95 |

## Gate decision

The v5 classifier is suitable for continued integration as a candidate. Strict
Gate 2 remains **PARTIAL**: the existing validation regression and all four
gesture recalls pass, while independent rejection validation, multi-performer
coverage, the no-touch dance test, and latency measurement remain open.
