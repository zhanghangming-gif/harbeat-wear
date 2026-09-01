# Flow Wear Gateway (RK3588)

This directory contains the RK3588 side of Flow Wrist V0.1. It is deliberately
separate from the older `flow-ring-gateway`: Wrist commands change the music
direction and require authoritative progress snapshots; Ring gestures trigger
short effects and use a different protocol.

## Current scope

Implemented:

- frozen BLE v1 command decoding, Catalog and Snapshot encoding;
- one-command-at-a-time controller with command ID deduplication;
- authoritative monotonic Snapshot revisions;
- Engine IPC v1 over an AF_UNIX NDJSON socket;
- Engine handshake, state reconciliation, request correlation and progress;
- atomic persistent state and restart-safe behavior;
- local control socket and `flow-wearctl`;
- development-only Fake Engine;
- separate Cypher adapter process with catalog-based energy/style selection;
- BlueZ D-Bus pairing window, restricted Agent, reconnect and remote GATT code;
- fixed GATT initialization sequence behind an injectable port;
- pairing candidate selection and bounded reconnect backoff;
- systemd, tmpfiles and logrotate packaging.

Not claimed as verified:

- BlueZ pairing, bonding, scanning and remote GATT on RK3588;
- real Wrist communication;
- real music selection and 10–20 second audio transition.

Bluetooth verification remains blocked until a controller is installed. Real
music switching also requires a populated catalog and cached audio. The existing
Cypher socket at `/tmp/cypher-audio.sock` is a legacy length-prefixed playback
API, not the direction-selection API required by Flow Wrist.

`flow-wear-cypher-adapter` now provides that Engine IPC v1 boundary without
changing Cypher or the Ring gateway. It reads a dedicated music catalog, selects
a different cached track, calls Cypher's existing `validate_cache` and `xfade`
commands, and reports progress back to the Wrist gateway. The example catalog
contains placeholder IDs only; copy it to `/etc/flow-wear/music-catalog.json`
and replace every entry with real cached songs before starting the adapter.

## Architecture

```text
Flow Wrist -- BLE v1/CBOR --> GatewayController
                                  |
                                  | Engine IPC v1 / NDJSON
                                  v
                            Music Engine
```

The Gateway is the only Snapshot authority. It never treats a BLE indication
confirmation as a successful music change and never invents `current` or BPM.

## Development on RK3588 without Bluetooth

Python 3.10+ is supported because the current RK3588 image ships Python 3.10.12.

```bash
cd ~/flow-wear-gateway
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
./tools/test.sh -q
```

Run the fake Engine and Gateway in separate terminals:

```bash
.venv/bin/flow-wear-fake-engine \
  --socket /tmp/flow-wear/engine.sock \
  --transition-seconds 12
```

```bash
FLOW_WEAR_LOG_FILE=/tmp/flow-wear/gateway.jsonl \
.venv/bin/flow-wear-gateway --no-ble \
  --engine-socket /tmp/flow-wear/engine.sock \
  --control-socket /tmp/flow-wear/gateway-control.sock \
  --state-file /tmp/flow-wear/state.json
```

Inspect it and inject a command without using Bluetooth:

```bash
.venv/bin/flow-wearctl --socket /tmp/flow-wear/gateway-control.sock status
.venv/bin/flow-wearctl --socket /tmp/flow-wear/gateway-control.sock \
  simulate-command --id 42 --op set_energy --value 5
.venv/bin/flow-wearctl --socket /tmp/flow-wear/gateway-control.sock doctor
```

`doctor` must report Bluetooth checks as false on the current machine. That is
expected and must not be recorded as a passed Gate 1 BLE result.

## Frozen contracts

- Wrist is BLE Peripheral/GATT Server; RK3588 is Central/GATT Client.
- Energy is 1–5.
- Styles are `hiphop`, `breaking`, `funk`, and `locking`.
- Engine socket is `/run/flow-wear/engine.sock`.
- The Gateway waits for Engine `accepted`/`rejected`; it does not optimistically
  acknowledge a Wrist command.
- Duplicate Wrist command IDs never execute twice.
- `current` changes only when the Engine reports completion or reconciliation.

## Bluetooth integration status

`BlueZRemoteGatt` implements `RemoteGattPort` with `dbus-next`, and the service
connects it to `GattSession`. The required sequence is enforced:

1. encrypted/bonded link;
2. discover Flow Service;
3. subscribe to Command indications;
4. write Catalog with response;
5. write initial Snapshot with response;
6. only then report Wrist READY.

The code is present but intentionally unverified on hardware because the
current RK3588 has no usable HCI controller. After an adapter is installed,
run `flow-wearctl pair`, `flow-wearctl doctor`, and the Gate 1 test plan before
enabling the service for real music control.
