# C14 · SiliconECO handoff evidence

This is an engineering snapshot. [Continuation notes](../../tasks/c14/HANDOFF.md) give the exact verification state and the first steps for the next agent. The Codex and Claude Code records are offline fixtures. The reference control stopped in R4. No production provider was called in these C14 traces.

From the repository root, restore on the server system disk.

```bash
(cd rollout/c14 && sha256sum -c SHA256SUMS)
mkdir -p runs/c14-handoff
cat rollout/c14/handoff.tar.xz.part-* | tar -xJ -C runs/c14-handoff
(cd runs/c14-handoff/case-release && sha256sum -c BUILD_PROVENANCE.sha256)
```

The bundle contains the exact generated release case, the separate calibration case and offline reference snapshots and observations, both full fixture sessions including request and reply frames, EDA logs and selected gate/physical artifacts, the model catalogue and locked tool inventories. `evidence-index.json` describes contents and scope. Intermediate EDA object caches and upstream binary downloads are reproducible from the case generator, source lock and commands. The bundle excludes credentials and native home directories.
