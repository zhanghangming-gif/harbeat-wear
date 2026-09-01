# Flow Ring latency optimization results — 2026-09-01

## Scope

- Ring transport: bonded BLE to RK3588
- Audio output: RK ES8388 3.5 mm codec at 44.1 kHz
- Firmware: 0.1.0, gesture profile v5
- Active bank during live verification: `dj`

## Baseline diagnosis

- The seven product WAV files have no material leading silence. Their first
  -20 dB sample occurs between 0.0 and 6.1 ms.
- Historical Gateway receive-to-Audio-Engine acceptance was 0.857–2.473 ms.
  This is not the same as physical speaker-onset latency.
- The Audio Engine used a fixed 2048-frame callback block. At 44.1 kHz this is
  a 46.4 ms callback period, before device buffering and BLE latency.
- The Audio Engine did not explicitly request PortAudio's low-latency output
  profile.

## Changes

- Made Audio Engine callback block size and latency profile configurable.
- RK service now uses `CYPHER_AUDIO_BLOCK_SIZE=512` and
  `CYPHER_AUDIO_LATENCY=low` while remaining pinned to `es8388`.
- Removed the redundant `ring_status` socket request from the BLE event hot
  path. The `trigger_effect` response remains the authoritative readiness and
  acceptance check, so a failed Audio Engine request still produces a rejected
  business ACK.
- Timestamped BLE receipt before queueing, so `receive_to_audio_ms` now includes
  asyncio queue and worker scheduling.
- Suppressed an observed unhandled `BrokenPipeError` when a status client closes
  before its response is written.

## Verification

Audio Engine startup reported:

```text
blocksize=512 requested_latency=low actual_latency_ms=11.610
```

Three direct one-shot IPC requests completed in 1.294–1.914 ms. Nineteen
physical BLE gestures were then accepted with Gateway receive-to-audio values
of 1.829–3.599 ms (P50 2.596 ms, nearest-rank P95 3.599 ms). The set covered all
four gestures, including three accepted `flick_up` events.

No `sounddevice status`, underflow, overflow, xrun, traceback, or unhandled task
error was logged after deployment. The Audio Engine used approximately 4.2%
CPU and 48 MB RSS during the initial observation window.

Automated tests:

```text
Gateway BLE + USB: 18 tests — OK
RK App:             4 tests — OK
```

## Acceptance boundary

The software/device-buffer contribution has been reduced substantially, but
the formal requirement is physical gesture-result to speaker-onset P95 <=
100 ms. A synchronized electrical or acoustic measurement is still required
before marking that specification PASS; Gateway timestamps alone cannot prove
the instant when the speaker cone begins producing sound.
