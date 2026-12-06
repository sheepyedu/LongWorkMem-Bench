# C14 · SiliconECO

SiliconECO is a six-release engineering benchmark for a dual-hart Hazard3 RISC-V controller. Participants repair and integrate RTL, prepare a Sky130 B0 implementation, and make two scoped revisions against frozen manufacturing and customer records.

**Handoff snapshot.** The release pack, native-client fixture traces and partial reference replay are available. Final offline acceptance and live model evaluation are pending. Start with [HANDOFF.md](HANDOFF.md) and the [evidence index](../../rollout/c14/README.md).

- [Participant contract](public/TASK_CONTRACT.md) defines the workspace, eight `eco-cli` operations and freeze boundaries.
- [Source lock](source-lock.json) pins the upstream RTL, firmware, process models and tool sources.
- [Host continuation notes](HANDOFF.md) record reproducible commands, validated observations and unresolved faults.

Run project commands from the repository root on the server system disk. The host owns the hidden cases, scoring and future releases. A participant seat mounts only its editable workspace and released archive, and reaches a single model endpoint through the host relay.
