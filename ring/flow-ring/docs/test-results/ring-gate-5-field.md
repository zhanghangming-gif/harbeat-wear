# Ring Gate 5 — real-action field integration

Date: 2026-08-30

Status: **PARTIAL — core RK USB action loop demonstrated; release acceptance incomplete**

## Demonstrated path

```text
USER press -> IMU capture -> USER release -> profile v4 classification
-> USB event -> RK Audio Engine -> business ACK -> ring success LED
```

All four gestures (`punch_forward`, `flick_up`, `swipe_side`, and
`wrist_roll`) were classified on the ring and completed the RK USB event/ACK
loop. The success result was `feedback=1 pulses=1`. This establishes the
functional temporary closed loop; Windows was used only for build, flash,
serial observation, and offline analysis.

## Classifier and sampling evidence

- Firmware profile: v4, Q10 directional multi-prototype.
- Independent validation: 93.4% overall; per-gesture recall 91.4%–97.4%.
- Natural `flick_up` subset improved from 40% with v3 to 100% with v4.
- IMU trigger-stall fix survived repeated use, including one automatic recovery
  with `rearm_failures=0` and continued sampling.

## Audio and feedback evidence

- The RK ES8388/headphone output route was repaired and an audible speaker tone
  was confirmed.
- The Audio Engine accepts all four Chinese spoken-name WAV effects.
- The gateway sends accepted ACK only after the audio engine queues the
  one-shot; missing audio, socket errors, and timeouts return rejected ACKs.
- Repeated ACK delivery does not replay the effect because event results are
  cached and the ring ignores late duplicate ACKs.

## Acceptance matrix

| Requirement | Current result |
| --- | --- |
| Four actions recognized on hardware | PASS, one accepted RK loop observed for each |
| Event, audio request, ACK, success feedback | PASS on USB staging path |
| One sound at most per touch cycle | Implemented by event deduplication; fault-injection evidence still pending |
| Audio failure returns failure feedback | Implemented; physical failure-path test pending |
| Release-to-speaker P95 <= 100 ms | Not measured |
| Reconnect without backlog replay | Implemented; cable fault test pending |
| 30-minute no-touch dancing, zero false triggers | Not run |
| Eight-hour stability | Not run |
| Final gesture-to-spoken-name audible action test | Pending after latest remapping |
| Formal BLE field loop | Blocked: Bluetooth adapter has not arrived |

## Gate decision

The project has a usable USB development demonstration on the RK, including
real ring classification, gateway processing, ACK, and LED feedback. Gate 5
remains **PARTIAL** until timing, negative-motion, reconnect/failure, prolonged
stability, final spoken-name playback, and later BLE field tests are recorded.
