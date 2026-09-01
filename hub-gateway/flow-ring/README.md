# Flow Ring gateways

This directory contains two transport adapters for the RK3588 host:

- `usb_serial_gateway.py` is the current Gate 5 transport. It must run on the
  RK host, never on the Windows build/flash computer.
- `flow_ring_gateway.py` is the production BLE Central path. It pairs with the
  Ring, subscribes to indications, validates and deduplicates CBOR events,
  waits for the Audio Engine one-shot response, and only then writes the
  business ACK.

The USB gateway reads `USB_EVENT` lines from `/dev/ttyACM0`, maps the gesture
through the active `performance` or `dj` bank, and calls the Cypher Audio Engine
over `/tmp/cypher-audio.sock`. It sends `status=accepted` only after the Audio
Engine confirms that the named effect was queued as a one-shot. Missing audio,
socket errors, and timeouts produce a rejected ACK. Repeated `event_id` values
return the cached ACK without replaying the effect.

## RK installation

```sh
cd /home/cat/flow-ring-gateway
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
sudo cp flow-ring-usb-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now flow-ring-usb-gateway.service
systemctl status flow-ring-usb-gateway.service
```

For BLE operation, install the same directory and virtual environment, then
switch from the temporary USB service:

```sh
sudo cp flow-ring-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl disable --now flow-ring-usb-gateway.service
sudo systemctl enable --now flow-ring-gateway.service
systemctl status flow-ring-gateway.service
```

The BLE service requires a powered `hci0`, BlueZ, and membership in the
`bluetooth` group. First discovery matches the complete Ring service UUID.
After pairing, the selected BlueZ device identity is persisted and preferred
on reconnect. Backoff is 1, 2, 4, 8, then 10 seconds with jitter.

The service account needs `dialout` access. While the ring is disconnected,
the service stays active and logs `USB_GATEWAY_WAITING` at most once every 30
seconds. Plugging the ring into the RK should make it reconnect automatically.

## Audio assets

The two selectable banks use the product mappings from the Ring V0.1 design:

| Gesture | `performance` | `dj` |
|---|---|---|
| `punch_forward` | `snare_impact` | `bass_drop` |
| `flick_up` | `air_horn` | `whoosh` |
| `swipe_side` | `beat_stutter` | `scratch` |
| `wrist_roll` | `bass_drop` | `spinback` |

The named effect keys supported by the Audio Engine are:

`snare_impact`, `air_horn`, `beat_stutter`, `bass_drop`, `whoosh`, `scratch`,
and `spinback`.

The optional classifier-debug assets `gesture_punch_forward`,
`gesture_flick_up`, `gesture_swipe_side`, and `gesture_wrist_roll` remain in
`rk-integration/gesture-name-audio/`, but are not used by the production bank
configuration.

The generated Chinese WAV files and the idempotent RK installer are under
`rk-integration/gesture-name-audio/`. They remain useful as a classifier debug
mode, but that installer deliberately replaces both bank mappings and must not
be run for the normal App-controlled performance configuration.

`generate_ring_audio_fixtures.py` creates deterministic development-only WAV
fixtures and a SHA-256 manifest. They are useful for integration testing but
are not licensed production sound assets.

## Local control API

The Edge Agent talks to `/run/cypher/ring-gateway.sock` using a four-byte
big-endian length followed by JSON. Supported requests are:

```json
{"cmd":"status"}
{"cmd":"set_bank","bank":"performance"}
{"cmd":"set_bank","bank":"dj"}
```

Bank changes are written atomically to `/home/cat/cypher/config/ring.json`.

## Tests

```sh
python -m unittest discover -s tests -v
```

The unit tests use a fake Audio Engine and do not touch a serial port or play
sound. The physical USB event/audio/ACK loop must be tested only with the ring
plugged into the RK.
