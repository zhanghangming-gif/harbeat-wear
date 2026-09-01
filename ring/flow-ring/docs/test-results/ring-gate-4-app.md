# Ring Gate 4 — application selection and bank control

Date: 2026-09-01

Status: **PASS — on-device UI, distinct banks, persistence, failure recovery,
and restart behavior are implemented and verified**

## Gate requirement

Gate 4 requires an end-user Ring status card and a two-bank selector. The bank
must be persisted on the RK3588 and remain selected after restarting the App,
Edge Agent, or Ring Gateway. Closing the UI must not affect the real-time
Ring-to-audio path. Offline, audio-not-ready, missing-effect, and failed-save
states must be shown truthfully, and a rejected bank update must restore the
value actually held by the Gateway.

The deployed implementation is a local Chromium kiosk rather than Flutter.
This is an intentional target-specific stack choice for the attached RK3588
touchscreen and satisfies the same Gate 4 behavior contract. It does not add the
out-of-scope eight-slot sound editor or move energy/dance-style controls into
the Ring card.

## Implemented application behavior

- `flow-ring-app.service` serves the UI on `127.0.0.1:8765` and is enabled at
  boot; a GNOME autostart entry launches Chromium in kiosk mode.
- The status card displays BLE connection, secure pairing, battery, device ID,
  firmware, gesture profile, audio readiness, missing effects, and actionable
  errors.
- The activity card displays the latest gesture, mapped audio key, and event
  time.
- The two-segment selector exposes `performance` and `dj`, displays the four
  mappings in the selected bank, and reports saving, success, and failure.
- A failed bank write re-reads live status and rolls the selector back to the
  server value.
- An Edge Agent outage produces an explicit offline banner and retry action;
  retry restores the live card after service recovery.
- Status polling is display-only. The browser is not in the real-time gesture
  path, and closing it does not stop BLE event or audio processing.
- The loopback App proxy forwards only `GET /v1/ring/status` and
  `PUT /v1/ring/bank`. The optional Edge token remains server-side and is not
  exposed to browser JavaScript.

## Distinct production banks

The deployed Gateway uses the required stable audio keys:

| Gesture | `performance` | `dj` |
| --- | --- | --- |
| `punch_forward` | `snare_impact` | `bass_drop` |
| `flick_up` | `air_horn` | `whoosh` |
| `swipe_side` | `beat_stutter` | `scratch` |
| `wrist_roll` | `bass_drop` | `spinback` |

All seven required effects are present (`missing_effects=[]`), and the two bank
mappings are validated by Gateway tests. Bank writes are atomically persisted
to `/home/cat/cypher/config/ring.json`; the selected value at final verification
was `dj`.

## Automated verification

### App proxy/server

Four Python tests pass and cover static delivery, status proxying, optional
token forwarding, valid bank persistence, and invalid bank rejection.

### Browser-level behavior

Three Playwright tests drive the real HTML/CSS/JavaScript in Chromium and pass:

1. Edge Agent offline state renders `RK 服务离线`, an actionable error, and a
   retry button; retry recovers connected and paired state.
2. Selecting `dj` renders `保存中…`, disables both bank controls while the PUT
   is pending, then renders `保存成功` and the success toast.
3. A failed PUT renders `保存失败`, translates the Gateway error, re-reads
   status, and restores the server's `performance` selection.

The repeatable suite is stored with the RK App and runs with:

```text
npm ci
npx playwright install chromium
npm run test:browser
```

Result on 2026-09-01: **3 passed (7.0 s)** using Playwright 1.62.1 and Chrome
151.0.7922.174.

### Gateway regression

Nineteen Gateway tests pass, including exact product mappings, persistence,
deduplication, BLE protocol behavior, saved-identity reconnect, audio failure,
and stale disconnect-error cleanup.

## Live RK3588 acceptance

The live application was inspected through its rendered browser DOM and showed:

- Ring connected and securely paired over BLE;
- battery 81%, firmware `0.1.0`, gesture profile v5;
- Audio Engine ready with no missing effects;
- current `dj` selection and its four correct mappings;
- latest `flick_up -> whoosh` activity.

The required restart matrix was executed with `dj` selected:

| Restarted component | Persisted bank | Result |
| --- | --- | --- |
| `flow-ring-app.service` | `dj` | App health and live status recovered |
| `cypher-edge-agent.service` | `dj` | App proxy and live status recovered |
| `flow-ring-gateway.service` | `dj` | BLE reconnected automatically; audio ready |

The Gateway restart exposed a stale `last_error=disconnected` value after BLE
had already reconnected. The Gateway now clears only that resolved transport
error while preserving unrelated audio/configuration errors. A regression test
was added, the fix was deployed, and the final live status was connected,
paired, bank `dj`, audio ready, no missing effects, and `last_error=null`.

All four services were active after the test:

- `flow-ring-app.service`
- `cypher-edge-agent.service`
- `flow-ring-gateway.service`
- `cypher-audio-engine.service`

## Evidence locations

- App implementation and deployment record:
  `hub-gateway/flow-ring/rk-app/`
- Browser automation commit: `193a727`
- Reconnect-status correction and regression test: `2abd42d`
- This Gate report: `ring/flow-ring/docs/test-results/ring-gate-4-app.md`

## Gate decision

Gate 4 is **PASS**. The user-facing selection flow, two distinct sound banks,
persistence, offline/retry behavior, failed-save rollback, BLE-backed live
status, and required service restart behavior are all implemented and verified.
Acoustic end-to-end latency and long-duration dance testing remain Gate 5
activities and do not block this gate.
