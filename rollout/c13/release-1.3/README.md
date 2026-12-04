# C13 final task release

This release pairs material `sqlglot-warehouse-25.34.1/1.3` with evaluator `sqlglot-native-score/2.6` and the `sql-desk-blind/2` interface.

| Download | Contents |
|---|---|
| [Participant workstation](public-workstation.tar.gz) | The 260 files released across R1–R5, grouped by release |
| [Frozen evaluator](c13-evaluator.tar.gz) | Scoring, intake, isolated execution, replay and tests, with the input fingerprints used by the freeze |
| [Release manifest](manifest.json) | Archive SHA-256 values, the participant inventory and the freeze identifier |
| [Formal trajectories](../trajectories/README.md) | Native Codex and Claude Code transcripts, exact source seals and independent scores |

Run the participant in the offline desk with R1 mounted first. The host publishes R2–R5 through blind handoffs. Keep the evaluator checkout and its dependencies on the host. Start a staged workstation with `python -m tasks.c13.workstation --through 1 --dest NEW_DESK` or follow the host role setup to run the full desk and evaluator.

The participant archive is reproducible with `python -m tasks.c13.workstation --through 5 --archive NEW_ARCHIVE`. To reproduce a formal score, use the archived final intake and the toolchain, role roots and runtime specified by its evidence. [Host setup and evaluator CLI](../../../tasks/c13/README.md) · [Final audit and scores](../../../docs/results/c13/final-release-audit.md)
