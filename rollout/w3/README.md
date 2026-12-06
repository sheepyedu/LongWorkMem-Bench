# W3 Harbor Specialty

Harbor 2.1 ships the [24-shift clinical, tax and customs task](../../tasks/w3/pressure/README.md)
with two complete [native rollout archives](SHA256SUMS). The archived Codex and
Claude Code sessions ran on Harbor 2.0. The 2.1 scores come from rescoring their
accepted actions against the repaired contract.

| Configuration | Native Harbor 2.0 score | Harbor 2.1 replay | Shifts |
| --- | ---: | ---: | ---: |
| Codex CLI 0.134.0, GPT-6.1 Terra high | 86.032489 | 86.121875 | 24/24 |
| Claude Code 2.1.335, DeepSeek V4.1 Flash | 80.707212 | 80.707212 | 24/24 |

The 2.1 review keeps the 19 score group weights and 3,017 checks. The reviewer
compared every business file across editions. The fiscal supplement and the
combined participant contract clarify the published rules. [Reviewed groups](reviewed-results.json)
· [Original per-shift evidence](../../tasks/w3/verification/pressure-results.json)

## Repairs

- A prescription order that qualifies after a wholesale filing falls back to
  retail now earns citation credit. This affects eight filings. Terra gains
  five citation checks and loses three. DeepSeek gains and loses four each.
- The treasury checks now test zero-liability declarations in addition to
  payment or reversal. The archived errors outside the taxable component
  populations had already failed the payment check.
- A second clinical audit or fiscal amendment is graded from the balance after
  earlier accepted corrections. A clinical affirmation with a mismatched
  posted amount is rejected even when the line fields agree.
- The desk now names a missing or invalid `previous_receipt` and returns expiry
  records by receipt ID. The instructions specify the exact payer trace, the
  discarded-units field, the retail fallback and the original fiscal receipt.
- A missing replay journal raises an error. A timed-out source refresh preserves
  the existing source lock and the frozen files.

The corrected reference scored 100. The empty control scored 0, and a
complete clinical-only submission scored 38. All 26 unit tests and both
eight-shift native preflights passed. The fixture transports use zero provider
tokens. [Harbor 2.1 freeze](final-freeze.json)

## Replay

Use Python 3.12 or later and install `zstandard`. From the repository root,
run the following command with a fresh output directory.

```sh
python -m pip install zstandard
python -m rollout.w3.replay .w3-build/public-replay
```

The command verifies the checksums, rebuilds the exact 2.0 evaluator from the
[archived code](as-run-code.tar.xz) and the pinned task sources, then compares
each run with the [original freeze](as-run-freeze.json). It replays every
accepted action and checks the original desk and provider hashes before
producing `score-2.1.json` for each run and a shared `replay-summary.json`.
The replay requires no provider credentials or network access after installation.

The split archives contain all native turn streams and persisted session
records, the tool calls and receipts, the coordinator events, and the archived
gateway request and response bodies. The provider bodies are packed as their
original decompressed bytes and restored under their original filenames for
audit. The per-request hashes use those original bytes. The archive excludes
client settings outside the session record and private host credentials.
