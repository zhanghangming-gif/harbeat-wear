# Flow Ring gateways

This directory contains two transport adapters for the RK3588 host:

- `usb_serial_gateway.py` is the current Gate 5 transport. It must run on the
  RK host, never on the Windows build/flash computer.
- `flow_ring_gateway.py` is the earlier BLE Gate 3 adapter and remains available
  for the later BLE bring-up work.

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

The service account needs `dialout` access. While the ring is disconnected,
the service stays active and logs `USB_GATEWAY_WAITING` at most once every 30
seconds. Plugging the ring into the RK should make it reconnect automatically.

## Audio assets

The current classifier-debug mapping speaks the recognized Chinese gesture
name. Both banks intentionally use the same four keys while this mode is
active:

`gesture_punch_forward`, `gesture_flick_up`, `gesture_swipe_side`, and
`gesture_wrist_roll`.

The earlier development effect keys remain supported by the Audio Engine:

`snare_impact`, `air_horn`, `beat_stutter`, `bass_drop`, `whoosh`, `scratch`,
and `spinback`.

The generated Chinese WAV files and the idempotent RK installer are under
`rk-integration/gesture-name-audio/`. Run the installer on the RK after copying
the WAV files into `/home/cat/cypher/samples/`.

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
