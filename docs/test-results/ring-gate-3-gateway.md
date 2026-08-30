# Ring Gate 3 - RK3588 gateway

Status: implementation ready, hardware acceptance pending

## Implemented

- Linux/Python BLE scanner for `FLOW-RING` devices.
- Ring BLE v1 Event indication subscription.
- CBOR `gesture_event` decoding.
- Gesture-to-audio-key mapping in `gateway.json`.
- Accepted business ACK written to the Ring ACK characteristic.
- Duplicate event suppression by `(boot_id, event_id)`.
- Automatic reconnect after disconnect or scan failure.
- systemd service unit with restart policy.

## Files

- `hub-gateway/flow_ring_gateway.py`
- `hub-gateway/gateway.json`
- `hub-gateway/requirements.txt`
- `hub-gateway/flow-ring-gateway.service`
- `hub-gateway/README.md`

## Pending on RK3588

- Install dependencies and BlueZ permissions.
- Confirm the Bluetooth adapter can discover the ring.
- Pair/connect to the ring and subscribe to indications.
- Trigger one event and verify the ring receives the ACK.
- Connect `player_command` to the selected audio backend.
- Verify reconnect after ring and adapter restarts.
