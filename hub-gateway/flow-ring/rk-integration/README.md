# Cypher integration patch

`cypher-ring-integration.patch` records the changes deployed on the RK host to
the separate `/home/cat/cypher` Audio Engine and Edge Agent source tree. Apply
it from the Cypher source root with `git apply` (or inspect/apply the hunks when
that tree is not a Git checkout). Then apply
`cypher-ring-idle-one-shot.patch`; it keeps Ring effects audible when the Audio
Engine is idle or the previous song has ended. Restart after both patches:

```sh
sudo systemctl restart cypher-audio-engine.service
sudo systemctl restart cypher-edge-agent.service
```

The patch adds named Ring one-shot effects and the authenticated Ring status and
bank endpoints. The Flow Ring Gateway itself remains in the parent directory.

Before deployment on 2026-08-30, timestamped source backups and a tar backup of
the previous Gateway were created on the RK host.
