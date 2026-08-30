# Flow Ring power measurement template

Status: **NOT MEASURED**

Target: Seeed Studio XIAO nRF54L15 Sense development board, then custom ring hardware

Battery telemetry around 4.03 V / 81% proves the ADC path works. It does not
measure load current or predict battery life. Fill this report only with an
inline current probe or power analyzer connected and note whether USB/debug
hardware is attached.

## Equipment and setup

| Field | Value |
| --- | --- |
| Date / operator | |
| Firmware commit / profile | |
| Board revision | |
| Supply / battery | |
| Analyzer model and range | |
| Sample rate | |
| USB connected? | |
| Debug probe connected? | |
| BLE connection interval / PHY | |
| LED/LRA hardware | |
| Ambient temperature | |

## Measurements

| State | Duration | Mean mA | P95 mA | Peak mA | Notes / raw-log path |
| --- | ---: | ---: | ---: | ---: | --- |
| Idle, not connected | | | | | |
| BLE advertising | | | | | |
| BLE connected, idle | | | | | |
| USER held / ARMED sampling | | | | | |
| Release and local classification | | | | | |
| Event indication + ACK | | | | | |
| Success LED pulse | | | | | |
| Failure LED pulse | | | | | |
| Future LRA pulse | | | | | Gate 6 hardware |

## Battery-life estimate

Record the workload assumptions instead of extrapolating from a single peak:

```text
usable_capacity_mAh =
idle_fraction =
armed_events_per_hour =
average_armed_seconds =
feedback_events_per_hour =
estimated_average_mA =
estimated_runtime_hours = usable_capacity_mAh / estimated_average_mA
```

## Open items

- No current-consumption samples have been captured yet.
- BLE current cannot be measured in the intended RK scenario until the adapter
  arrives and the BLE connection is stable.
- Gate 6 must repeat the measurements with the real haptic driver, LRA, battery,
  charger, and custom PCB because the development board and LED are not
  representative of the final product.
