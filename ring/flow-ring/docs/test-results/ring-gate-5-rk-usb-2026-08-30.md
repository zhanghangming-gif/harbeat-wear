# Ring Gate 5 — RK USB session record, 2026-08-30

Status: **functional USB development loop demonstrated**

This is the dated session note. The maintained acceptance report is
`docs/test-results/ring-gate-5-field.md`.

## Session results

- `flow-ring-usb-gateway.service`, `cypher-audio-engine.service`, and
  `cypher-edge-agent.service` were active on the RK.
- Profile v4 classified `punch_forward`, `flick_up`, `swipe_side`, and
  `wrist_roll` in physical use.
- Each gesture produced a `USB_EVENT`, accepted Gateway ACK, matching ring ACK,
  and one-pulse success feedback.
- The previous `samples=0` problem was traced to an IMU trigger stall, fixed,
  flashed, and subsequently recovered automatically without stopping sampling.
- The ES8388/headphone route was corrected and audible output was confirmed.
- The final debug mapping was changed from DJ effects to four Chinese spoken
  gesture names; all assets loaded and a direct `gesture_flick_up` one-shot was
  accepted.

## Still not established by this session

- formal release-to-speaker P95;
- 30-minute no-touch dance rejection;
- cable unplug/replug and explicit audio-failure tests;
- eight-hour stability;
- BLE transport, because its adapter is not yet available;
- a final physical gesture-to-spoken-name audible confirmation after remapping.
