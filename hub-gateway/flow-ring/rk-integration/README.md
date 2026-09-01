# Cypher integration patch

`cypher-ring-integration.patch` records the changes deployed on the RK host to
the separate `/home/cat/cypher` Audio Engine and Edge Agent source tree. Apply
it from the Cypher source root with `git apply` (or inspect/apply the hunks when
that tree is not a Git checkout). The deployed Cypher tree currently has mixed
line endings, so use `git apply --ignore-space-change --ignore-whitespace` when
needed. Then apply `cypher-ring-idle-one-shot.patch`;
it keeps Ring effects audible when the Audio Engine is idle or the previous
song has ended. Finally apply `cypher-ring-low-latency.patch` so the callback
block size and requested device latency can be configured without changing the
engine defaults. Restart after the patches:

```sh
sudo systemctl restart cypher-audio-engine.service
sudo systemctl restart cypher-edge-agent.service
```

The patch adds named Ring one-shot effects and the authenticated Ring status and
bank endpoints. The Flow Ring Gateway itself remains in the parent directory.

Before deployment on 2026-08-30, timestamped source backups and a tar backup of
the previous Gateway were created on the RK host.

## RK 3.5 mm audio output

When a DP display is attached, PulseAudio may make the display the default sink.
The Cypher Audio Engine then follows that sink even when the external speaker is
connected to the RK ES8388 3.5 mm jack. Install the included systemd drop-in to
pin the engine to the codec:

```sh
sudo install -d /etc/systemd/system/cypher-audio-engine.service.d
sudo install -m 0644 cypher-audio-engine-es8388.conf \
  /etc/systemd/system/cypher-audio-engine.service.d/10-es8388-output.conf
sudo systemctl daemon-reload
sudo systemctl restart cypher-audio-engine.service
```

This setting is independent of the GNOME/PulseAudio default sink and survives
display hot-plug and reboot.

The same drop-in selects a 512-frame callback block and the ALSA low-latency
profile. At 44.1 kHz, the callback period falls from 46.4 ms to 11.6 ms. The
engine startup log records the requested settings and PortAudio's actual output
latency. If the RK reports sustained callback underflows, return the block size
to 1024 before changing any gesture or BLE behavior.
