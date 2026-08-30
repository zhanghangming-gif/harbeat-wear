# Ring Gate 0 — Windows environment smoke test

Date: 2026-08-30

Status: **PARTIAL — development environment usable; original `hello_world` artifact not retained**

## Environment

| Item | Observed value |
| --- | --- |
| Host OS | Microsoft Windows 11 Home China, 10.0.26200 build 26200, x64 |
| nRF Connect SDK | 3.4.0 LTS (`D:\ncs\v3.4.0`) |
| Toolchain | `D:\ncs\toolchains\dcbdc366a1` |
| Python | 3.12.4 |
| pyOCD | 0.42.0 |
| CMake | 4.2.1 |
| Ninja | 1.13.2 |
| Git | 2.48.1.windows.1 |
| Target board | Seeed Studio XIAO nRF54L15 Sense |
| CMSIS-DAP probe | `33F15593` when the ring is connected to Windows |

## Commands used

```powershell
$env:PATH="D:\ncs\toolchains\dcbdc366a1\opt\bin;$env:PATH"
& "D:\ncs\toolchains\dcbdc366a1\opt\bin\python.exe" -m pyocd list

Set-Location D:\ncs\v3.4.0
west build -b xiao_nrf54l15/nrf54l15/cpuapp `
  D:\work\harbeat\firmware\flow-ring `
  -d D:\work\harbeat\build\flow-ring-gate5-usb --pristine -- `
  '-DEXTRA_CONF_FILE=boards/gate5_usb.conf'

& "D:\ncs\toolchains\dcbdc366a1\opt\bin\python.exe" -m pyocd flash `
  -t nrf54l -u 33F15593 `
  D:\work\harbeat\build\flow-ring-gate5-usb\flow-ring\zephyr\zephyr.hex
```

## Raw result summary

- pyOCD detected `Seeed Studio XIAO nrf54 CMSIS-DAP`, probe `33F15593`.
- The current Gate 5 image built successfully: FLASH 258928 B / 1524 KB
  (16.59%); RAM 59194 B / 256 KB (22.58%).
- pyOCD completed programming with exit code 0.
- The restored application booted, initialized the IMU at 208 Hz, and produced
  UART diagnostics.

## Failed items and retests

- The design requested a separate official Zephyr `hello_world` build/flash
  record. That original console log or screenshot was not retained. Later,
  stronger project build/flash evidence proves the environment is functional,
  but it does not reconstruct that missing artifact.
- Running `west build` outside `D:\ncs\v3.4.0` produced `unknown command
  "build"`; rerunning inside the NCS workspace resolved it.
- A later `pyocd list` with the ring physically connected to the RK showed no
  probe. This is expected and is not a toolchain failure.

## Gate decision

The Windows build, flash, and serial environment is operational. Gate 0 is
kept **PARTIAL** only because the originally required standalone `hello_world`
evidence is unavailable. Windows is not used for the USB audio closed loop.
