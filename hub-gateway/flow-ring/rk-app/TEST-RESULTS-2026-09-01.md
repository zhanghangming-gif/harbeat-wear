# Flow Ring RK App deployment results — 2026-09-01

## Target

- Host: RK3588 (`lubancat`), ARM64
- OS: Ubuntu 22.04.5 LTS, Linux 6.1.84
- Display session: GNOME on Wayland, 2560 × 1440
- Browser: Chromium 114.0.5735.35
- App URL: `http://127.0.0.1:8765`
- Ring transport: BLE

## Automated tests

Executed on the RK with Python 3.10.12:

```text
python3 -m unittest discover -s tests -v
Ran 4 tests in 1.025s — OK
```

The tests cover static app delivery, status proxying, optional Edge token
forwarding, supported bank persistence, and invalid bank rejection.

Executed against the deployed Gateway source and product bank configuration:

```text
.venv/bin/python -m unittest discover -s tests -v
Ran 10 tests in 0.060s — OK
```

This includes exact `performance` and `dj` gesture-to-effect mappings and a
regression check that the shared config retains the required BLE device-state,
pairing, and reconnect fields.

## Live verification

- `flow-ring-app.service`: active
- `flow-ring-gateway.service`: active
- `cypher-edge-agent.service`: active
- `cypher-audio-engine.service`: active
- Chromium kiosk launched in the current GNOME session and configured for
  desktop autostart.
- App health endpoint returned `{"ok":true}`.
- Live status returned connected/paired BLE, firmware `0.1.0`, gesture profile
  `5`, battery `81`, audio ready, and no missing effects.
- Touch UI switched `performance -> dj -> performance` through the App proxy.
  Both writes returned success and `/home/cat/cypher/config/ring.json` contained
  the selected bank after each write. The final bank was restored to
  `performance`.

## Failure and recovery record

The first staged Gateway config copied from the repository predated the BLE
deployment and omitted `device_state_path`. The Gateway rejected it and entered
systemd auto-restart. The timestamped live config backup was immediately
restored; it already contained the correct seven product effect mappings. The
repository config was then updated with the BLE reconnect, pairing, scan, and
device-state fields. After restart the Gateway reconnected and the final App
status returned `last_error: null`.

## 3.5 mm output correction

After the display was attached, PulseAudio selected the DP sink as default.
That sink was muted at 0%, and the running Audio Engine stream was attached to
it, while the ES8388 analog sink was unmuted. A systemd drop-in now pins
`CYPHER_AUDIO_DEVICE=es8388`, so display hot-plug cannot redirect playback.

After the Audio Engine restart, its log reported:

```text
output stream started device=1
name=rockchip-es8388: dailink-multicodecs ES8323 HiFi-0 (hw:2,0)
```

The codec headphone path and hardware switch were on, Output 1 was 82%, and a
direct `snare_impact` request returned `action: one_shot`. The Audio Engine and
Ring App both remained ready after the test.
