# Flow Ring Gate 2 data tools

The data collection firmware buffers one touch-gated window at 208 Hz. Hold
USER, perform exactly one gesture in less than 1.2 seconds, then release USER.

Run the collector from the repository root:

```powershell
py -3 tools\ring-data\collect.py `
  --label punch_forward --repetitions 10 --performer-id P01 `
  --session-id P01-S01 --orientation x-forward-y-left-z-up `
  --intensity medium --context standing --split tuning
```

Use a separate session and `--split validation` for held-out trials. Never use
validation trials to edit profile thresholds.

Replay one or more session files:

```powershell
py -3 tools\ring-data\replay.py `
  data\ring-gestures\P01-S01\samples.csv `
  --split validation
```

`ring/flow-ring/profiles/gesture_profile_v1.json` is deliberately marked `untuned`. It is a candidate
feature/scoring definition, not an accepted default profile. Change its status
only after an independent validation set meets the Gate 2 metrics.
