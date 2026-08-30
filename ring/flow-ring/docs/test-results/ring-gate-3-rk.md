# Ring Gate 3 — RK3588 gateway and transport

Date: 2026-08-30

Status: **PARTIAL — USB staging loop works; formal BLE acceptance blocked**

## Implemented

- BLE gateway: scan `FLOW-RING`, subscribe to Ring BLE v1 indications, decode
  CBOR events, map gestures, send business ACKs, deduplicate by
  `(boot_id,event_id)`, and reconnect automatically.
- USB staging gateway: reconnect `/dev/ttyACM0`, parse `USB_EVENT`, call the
  Cypher Audio Engine, return accepted/rejected ACKs, cache 128 event results,
  and expose a local bank/status control socket.
- systemd services for the RK deployment.
- Chinese spoken-name assets for all four gestures and an idempotent installer.

## RK USB evidence

The USB loop was run only on the RK. Profile v4 produced one accepted end-to-end
event for each gesture:

| Gesture | Ring classification | Gateway ACK | Ring result |
| --- | --- | --- | --- |
| `punch_forward` | observed | `status=accepted` | matching ACK, success LED |
| `flick_up` | observed | `status=accepted` | matching ACK, success LED |
| `swipe_side` | observed | `status=accepted` | matching ACK, success LED |
| `wrist_roll` | observed | `status=accepted` | matching ACK, success LED |

The observed sequence was:

```text
gesture_engine: classified gesture=<gesture> profile=v4
app_controller: USB_EVENT ... event_id=N
USB_GATEWAY_ACK ACK event_id=N status=accepted audio_key=<key>
app_controller: USB_ACK status=accepted event_id=N via uart interrupt
haptic_mock_led: feedback=1 pulses=1
```

Late duplicate ACK copies were logged as `USB_ACK ignored ... pending=0`.
This is expected because the gateway repeats the same ACK for serial
reliability; deduplication prevents replaying audio.

## Audio deployment evidence

- ES8388 headphone output was selected, unmuted, and set to 70%; the ALSA state
  was saved with `sudo alsactl store 2`.
- A five-second 800 Hz speaker check became audible after correcting the
  headphone mixer route.
- The Audio Engine loaded all four `gesture_*` WAV assets with no missing
  effects.
- A direct `gesture_flick_up` request was accepted as a one-shot.
- Both banks currently map to the spoken Chinese action names for classifier
  debugging. Distinct music banks are intentionally not active.

## BLE blocker

The formal Gate 3 transport is BLE. The required RK Bluetooth adapter has not
arrived, so these items were not attempted and must not be described as passed:

- stable RK `hci0` registration and a generic BLE connection baseline;
- discovery and connection to the ring;
- GATT indication subscription and BLE business ACK;
- BLE disconnect/reconnect and no-backlog-replay tests.

## Remaining acceptance work

- After the adapter arrives, run the BLE tests above and capture raw logs.
- Measure release-to-speaker and release-to-ACK P50/P95; existing log timing is
  functional evidence, not a formal latency measurement.
- Test USB cable unplug/replug recovery and audio failure rejection explicitly.
- Perform one final physical gesture-to-spoken-name audible check after the
  latest mapping change.

## Gate decision

The RK software and the complete USB development path are functional. Gate 3
remains **PARTIAL** because USB is a temporary staging transport and formal BLE
hardware validation is blocked by the missing adapter.
