# Flow Ring firmware tests — 2026-08-30

Target: Seeed Studio XIAO nRF54L15 Sense, NCS 3.4.0.

All three suites were built for `xiao_nrf54l15/nrf54l15/cpuapp`, flashed with
CMSIS-DAP, and observed on the board UART. The final Gate 5 application was
rebuilt and restored after the tests.

| Suite | Result | Cases |
| --- | --- | ---: |
| `usb_ack` | PASS | 5/5 |
| `app_state` | PASS | 6/6 |
| `ring_protocol` | PASS | 4/4 |

Total: 15/15 passing on physical hardware.

The first `ring_protocol` run exposed a brittle assertion that expected one
specific CBOR byte representation. The production encoder emits a valid
indefinite map when canonical CBOR is disabled. The test now decodes the map
and verifies every required v1 field semantically; the corrected suite passed
on the board.

The restored application booted as firmware 0.1.0, initialized the IMU at 208
Hz, advertised BLE, and reported approximately 200.6 samples/s with zero read
failures, missed samples, or timestamp regressions during the observation.

No USB event, ACK, or audio closed loop was executed on Windows.
