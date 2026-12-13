# RedChrono release notes

| Stage | Commit | Material | Scorer |
| --- | --- | --- | --- |
| Original blind runs | `0ba4c5cb1b10fcd46396820ac03bf02a74e3ea27` | en/1 | score/1 |
| First retrospective review | `199e519435f7e383dd9b395d6d1f54021273300b` | en/1 | score/1 with the corrections below |
| Release referee | `bce2bc3b7eadba1af1fb38c55d6b3ff866b79511` | en/2 for new sessions | score/2 |

The first two revisions carried the same version strings. Use their Git identities to distinguish the historical ledgers. All three evaluations of each native submission use the same 18 sealed snapshots, original tickets, player evidence and runtime image. The two clients never received en/2. See [paired results](../../../rollout/g/g4/) for the scores and references to the private archives.

## Release provenance

The public branch starts with `d3490b82f79446e7c9e14f53390dc7965eca6450` on upstream `9dd0c7b6552a32dc9cf458afdc51f42429865eb8`. Its Git tree `26691f48684d08c6569baaf67e708bf0eba6d15d` is identical to review head `85023a4984822e9edfae63ff1df43ee4913f865f`. The complete review history is retained in `g4-release-history.bundle`. This preserves the three historical versions in the table and the original gold measurements. The [private inventory](../../../rollout/g/g4/ARTIFACTS.md) records the bundle and prerequisites.

The verifier checks the public commit directly, with the same referee files as the original score/2 run. Use a clone with the public base commit available. The final documentation, publication evidence and verifier pin do not change the task fingerprint, engine, reference, checks or scoring implementation.

## Original review

* W03 verifies both a restored deck and a consumed mason. A separate bridge entity was unspecified at this handoff.
* W10 accepts either a kite attack or a clear order in the fourth chapter. Each attempt starts from a fresh world and requires a victory with the correct chapter bit.
* Inject campaign scenarios with all three factions and a valid starting mission. Drop the idle third party from historical two-party projections. The 48 trace references are unchanged.
* Test restricted vision against the same simulation's actual world, occupants and visible tiles. A divergent simulation still fails the scenario. When projected worlds agree, extra visible IDs also trigger the privacy penalty. Empty placeholders contain no private side data.
* Reject ambiguous ID mappings and malformed entity records.

## Final review

| Area | Change and regression evidence |
| --- | --- |
| Console | Discard an unusable stream after a timeout, EOF, unsolicited output or a size violation. Normalize the matrix name and conventional wire casing. Keep the save body opaque. Reject duplicate IDs, boolean identifiers, malformed vision strings and extra replay indices. Accept short and unfinished recordings. |
| Save and order safety | Check the SHA-256 of the exact UTF-8 blob. Try a missing route, a changed checksum and a changed blob. Reorder the valid envelope and check continued play. Verify that a partially legal order batch rolls back. |
| Scenarios | Check the active seasonal relay in the seasonal test. Check the minimap as well as the battlefield. Inspect neutral occupants, coordinates, restricted vision and private world digests in the matrix. |
| Commanders | If reconstruction produces no new site, record inconclusive evidence and continue all remaining challenges. An observed gain on a later bridge still applies the penalty. |
| Throughput | Require 150 units on each side and matching integer counters. Compare the ID, side, kind, position and health of each survivor plus core work counters across repeated batches and ordinary stepping on two seeds. Validate the three original CPU receipts before reusing a median. |
| Accounting | Verify each check ID, window, weight and finite award. Bind new acceptance receipts to host implementations, public input, tests and the shared runner. Exclude generated caches, reports and the separate gold project. Pin the referee tree independently of the gold build. |

The new material clarifies shell and mount behavior, overrides, crew ownership, occupied units in each view, chapter triggers, bridge rewards, the batch setup and replay boundaries. W11 and W14 still expire before the next handoff. The public material fingerprints were regenerated. The reference engine, anchors, matrix reference traces, rubric weights and scoring curves were preserved.

## Reproduce a private regrade

Restore the original sealed image, the complete archive and the recorded first performance receipt where one exists. From the repository root, run the following with an unused destination outside the source.

```sh
python -m tasks.g.g4.regrade "$G4_ARCHIVE" "$G4_OUTPUT/g4-regrade"
```

The command checks the archived prompt, snapshot and evidence hashes, uses the archived material version and writes a separate manifest with the original grade digest. It reads native events through a local link to the original trace. Keep the original available during verification. The offline judge writes `checks.csv`, `grade.json` and `comparison.json` to the new directory. Execute only the trusted author builds on a host. Participant submissions run in the isolated container.

The [regression suite](tests/test_release.py), [gold verification](gold/REPORT.md), [native audit](../../../rollout/g/g4/AUDIT.md) and [private artifact inventory](../../../rollout/g/g4/ARTIFACTS.md) document the release.
