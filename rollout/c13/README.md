# C13 · SQLGlot-to-C

Material 1.3 is the current five-round release. It includes the final participant workstation, scoring revision 2.6 and the checksum manifest. The formal trajectories retain their original material revision and include the latest sealed-source replays. [Final release](release-1.3/README.md) · [Trajectory downloads](trajectories/README.md) · [Final audit](../../docs/results/c13/final-release-audit.md)

The December 4 paired run used material revision 1.2 with the native Codex and Claude Code clients. Its sanitized ledger records both final seals, the released material at each request and both scoring revisions. [Paired formal audit](../../docs/results/c13/paired-formal-audit.md) · [Request hashes and grades](paired-formal-audit.json)

The native Codex Terra xhigh session preserves one API session, all five handoffs and the final source seal. The audit records both the original receipts and the corrected stage replays. [Terra xhigh audit](../../docs/results/c13/terra-xhigh-audit.md) · [Sanitized trajectory ledger](terra-xhigh-01.json)

Three continuous English Mode A sessions used GPT-6.1 Terra at high reasoning effort and the native Codex CLI. Each session received five successive releases and submitted source through the blind desk. The audit records the publicly visible stage decisions separately from the private final score. [Results and evaluator versions](../../docs/results/c13/README.md)

| Session | Participant environment | Evidence |
|---|---|---|
| terra-high-01 | Original hybrid stage verifier | [Request and tool ledger](../../docs/results/c13/terra-high-01.json) · [Source and feedback audit](../../docs/results/c13/first-run-audit.md) |
| terra-high-02 | Corrected public named-window example and stage reference | [Request and tool ledger](../../docs/results/c13/terra-high-02.json) · [Source and feedback audit](../../docs/results/c13/second-run-audit.md) |
| terra-high-03 | Final participant image, full upstream test dependencies and measured role seals | [Request and tool ledger](../../docs/results/c13/terra-high-03.json) · [Source and feedback audit](../../docs/results/c13/third-run-audit.md) |

Each ledger identifies the model request and response hashes, visible release inventory, terminal process outcomes, stage and final receipts, usage and clean scores. On the designated DSW host, the three run directories under `rollout/c13/20261203-mode-a/` contain the original request bodies, streamed responses, native sessions, raw terminal transport, participant egress journals and intake databases. The sibling `host-evidence/` contains the frozen evaluator packages, reference seals and calibration evidence. The host keeps these files private. [Calibration and role checks](../../docs/results/c13/calibration.md)

[Download all three participant transcripts and sealed submissions](trajectories/README.md) · [Public workstation and frozen evaluator archives](evaluators/README.md) · [Handoff and reproduction steps](../../docs/results/c13/HANDOFF.md)
