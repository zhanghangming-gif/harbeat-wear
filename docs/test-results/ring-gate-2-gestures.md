# Ring Gate 2 - gestures

Status: in progress — validation thresholds not met

## Versions

- Firmware: 0.1.0
- Gesture profile: 1 (`untuned`)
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

The dataset now contains 282 tuning trials and 168 held-out validation trials,
all from performer P01. Results on the validation split are:

| Classifier | Overall accuracy | Unknown rejection | Gesture recall summary |
| --- | ---: | ---: | --- |
| Deployed firmware heuristic v1 | 25.6% | 15.8% | punch 10%, flick 100%, swipe 0%, roll 0% |
| Offline nearest-centroid v2 | 50.0% | 57.9% | punch 10%, flick 26.5%, swipe 72.2%, roll 80% |

Neither classifier is eligible for Gate 2 acceptance. The offline v2 candidate
must not be described as deployed. A firmware-equivalent replay path and
`ring/flow-ring/profiles/firmware_heuristic_v1.json` now make the deployed behavior measurable.

The current data also covers only one performer. More performers, wearing
orientations, intensities, and dancing/interference negatives are still needed.

## Build and bring-up evidence

Build command (verified on Windows 11 with NCS 3.4.0):

```powershell
west build -b xiao_nrf54l15/nrf54l15/cpuapp `
  ring\flow-ring `
  -d build\flow-ring-gate2 --pristine -- `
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

First collection attempt timed out without a complete USER press/release window.
No empty or synthetic trial was added to the dataset. Retest pending.
