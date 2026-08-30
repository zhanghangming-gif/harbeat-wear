# Ring Gate 4 — application selection and bank control

Date: 2026-08-30

Status: **PARTIAL — backend control works; user application is not implemented**

## Implemented and verified

- Gateway control commands for `status` and `set_bank`.
- Two accepted bank names: `performance` and `dj`.
- Atomic persistence to `/home/cat/cypher/config/ring.json`.
- Authenticated RK Edge Agent endpoints:
  - `GET /v1/ring/status`
  - `PUT /v1/ring/bank`
- Bank selection survived a Gateway service restart.
- Invalid bank input returned HTTP 400 `invalid_bank`.

## Current debug-mode limitation

Both banks intentionally map each gesture to the same spoken Chinese action
name. This is useful while tuning the classifier, but it does not demonstrate
two visibly/audibly distinct production banks.

## Not implemented or not accepted

- Flutter/mobile card or other end-user bank-selection UI.
- User-facing connected/offline/error state and retry behavior.
- App restart, network loss, and rollback acceptance tests.
- Two distinct production sound banks and mapping verification.
- BLE-backed live state, because the RK Bluetooth adapter has not arrived.

## Gate decision

The RK control plane and persistence are ready for application integration.
Gate 4 is **PARTIAL** until the client UI and its field behavior are built and
verified with distinct banks.
