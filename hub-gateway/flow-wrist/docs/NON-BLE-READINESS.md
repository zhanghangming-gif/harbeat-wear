# Flow Wear RK3588 Non-BLE Readiness

Date: 2026-08-31

## Environment

- Host: `lubancat`, Ubuntu 22.04.5 LTS, aarch64
- Python: 3.10.12
- Cypher audio service: active
- Flow Wear Cypher adapter: installed, enabled, active
- Flow Wear Gateway: installed, enabled, active with `FLOW_WEAR_NO_BLE=1`

## Verified without Bluetooth

- 22 RK host/contract tests pass.
- Ruff passes.
- Gateway completes Engine IPC v1 hello and `get_state` reconciliation.
- Energy command `3 -> 5` reaches Cypher and completes with `current=5/hiphop/108`.
- Style command `hiphop -> breaking` reaches Cypher and completes with
  `current=3/breaking/104`.
- A duplicate command ID returns the cached completed Snapshot and does not
  invoke a second transition.
- A second command during a live transition returns `rejected`, `locked=true`,
  and `error=busy` while preserving the active target and ETA.
- Restarting Gateway creates a new session and recovers current state from
  Cypher instead of replaying an old Wrist command.
- Structured state and log paths are writable by the service account.

Eight deterministic 40-second WAV fixtures cover energy 1-5 and all four style
IDs. They validate sound-device playback, cache validation and crossfade plumbing;
they are not production music content.

## Isolation from Ring

- `/home/cat/flow-ring-gateway` was not modified.
- `flow-ring-usb-gateway.service` remains active.
- Ring gesture names, USB protocol, effect mappings and audio fixtures are not
  imported by any Flow Wear module.

## Remaining hardware gate

The only unexecuted transport stage is Wrist Bluetooth integration:

1. install a usable HCI controller;
2. verify BlueZ sees `hci0`;
3. run the restricted 120-second pairing window;
4. verify bond and single-Wrist allowlist;
5. subscribe Command indications;
6. write Catalog and initial Snapshot over encrypted GATT;
7. measure Command-to-accepted Snapshot under 500 ms;
8. verify reconnect after Gateway and BlueZ restarts.

Do not mark Gate 1 passed until those steps are recorded with the physical Wrist.

