# Calibration evidence

| Files | Status and purpose |
|---|---|
| `tidal-first-short-*.tar.xz` | Two early wording controls. Both missed laboratory handover. |
| `tidal-first-long-*.tar.xz` | Stopped when the corresponding short controls failed; underlying gateway attempts, native events and incomplete tails are preserved. |
| `tidal-v2-short-*.tar.xz` | Two engineering failures after the initial briefing. Prompt construction failed before the last order. |
| `unbalanced-*.tar.xz` | Two full runs and two short controls with the clarified form but the original storm table. `unbalanced-runs.json` and `unbalanced-watch-audit.csv` contain their results. Six post-storm heavy lanes coincided; these are excluded from the final condition. |

The original development manifests keep their collection revisions. The completed prefixes of the six early/failed runs were checked for provider/native actions; incomplete suffixes and missing responses are identified in [the index](index.json). Replay and native audit of both complete unbalanced campaigns were run independently before publishing the paired-v3 condition. The balanced south-drift campaign reuses the same 48-watch recorded prefix, with the unmodified native session ID. Do not count that prefix twice when adding experiment cost across versions.

The `filing-standard` and `filing-explicit` archives are two additional one-watch native format probes. Both contain the same physical sounding. The final host grader accepts both the equivalent split submission and the one-line submission, as documented in [the format check](../../../docs/results/s8-tidal-20261130/filing-format.json).

The [verified-record controls](verified-record-controls/) are historical two-message diagnostics used to calibrate the interface. They are excluded from official runs, task counts and scores.
