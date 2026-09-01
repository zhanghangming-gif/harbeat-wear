# Cypher integration patch

`cypher-ring-integration.patch` records the changes deployed on the RK host to
the separate `/home/cat/cypher` Audio Engine and Edge Agent source tree. Apply
it from the Cypher source root with `git apply` (or inspect/apply the hunks when
that tree is not a Git checkout), then restart:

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
