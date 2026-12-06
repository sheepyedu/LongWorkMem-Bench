# W3 · Harbor Specialty

[Harbor 2.1](pressure/README.md) is the current combined clinical, tax and trade task.
Its [native trajectories and offline replay](../../rollout/w3/README.md) cover both
24-shift trials. The rest of this page describes the clinical-only edition.

This Work benchmark runs one conversation for 24 daily cutoffs. The participant
handles 288 claim intakes, 70 reopened dockets, 276 appointment requests and
three ledger checkpoints across six campuses. The host freezes the actual
submitted rows, cash movements, allocation receipts and physical follow-through
at each cutoff.

- [Participant handbook](participant/TASK.md) describes the desk and filing contract.
- [Cross-shift design and scoring](design/harbor.md) records the dependencies, score groups and controls.
- [Source lock](data/source-lock.json) records the 24 original federal responses and hashes.
- [Audited native runs](verification/rollout-review.md) report both complete live trials and their replay.

Clinical administration records, plan terms, remittances and operating events
are fictional. Product identities, selected cartons and routes derive from
openFDA and DailyMed labels. RxNorm supplies common ingredient identifiers.
The FDA Purple Book establishes biologic classifications. The CMS and NCI
references supply the selected HCPCS descriptors and CMS change dates. The
GovInfo eCFR snapshot and OPM calendar support the filing deadline.

## Verify offline

Run from the repository root with Python 3.11 or later.

```sh
python -m tasks.w3.sources verify
python -m unittest discover -s tasks/w3/tests -v
docker build -t w3-harbor-participant:1 tasks/w3
```

The capture archive contains original compressed bytes. A new public data
capture is a new release input. Use the existing archive to replay this
instance. The runtime needs `tiktoken==0.11.0` and its archived o200k vocabulary
for local Claude count-token responses. Estimates do not count as provider
usage. Source PDFs also have participant-readable excerpts, extracted with
pypdf 5.9.0. Each source write stores its original SHA-256 and capture details.

## Run a blind evaluation

Give the participant only the isolated container and the six Harbor MCP
capabilities. Keep the checkout and evaluator on the host. Use absolute paths
to the Codex CLI executable, Claude Code executable and a Codex model catalogue
with a `gpt-6.1-terra` card. Use a private system-disk directory for the runs.

```sh
python -m tasks.w3.preflight codex "$DIR/codex-proof" --binary "$CODEX_BIN" --catalog "$CATALOG"
python -m tasks.w3.preflight claude "$DIR/claude-proof" --binary "$CLAUDE_BIN" --catalog "$CATALOG"
python -m tasks.w3.freeze "$DIR/freeze.json" --codex "$CODEX_BIN" --claude "$CLAUDE_BIN" \
  --catalog "$CATALOG" --codex-proof "$DIR/codex-proof" --claude-proof "$DIR/claude-proof"

python -m tasks.w3.native codex "$DIR/codex" --binary "$CODEX_BIN" --catalog "$CATALOG" --freeze "$DIR/freeze.json"
python -m tasks.w3.native claude "$DIR/claude" --binary "$CLAUDE_BIN" --catalog "$CATALOG" --freeze "$DIR/freeze.json"
```

Supply the corresponding provider credential in the host environment as
`OPENAI_API_KEY` or `ARK_API_KEY`. Codex uses GPT‑6.1 Terra at high effort
through the specified AffordableRouter Responses endpoint. Claude Code uses
DeepSeek V4.1 Flash through the specified Volcengine ARK v3 chat completion
endpoint. The host bridges native Claude streaming and MCP calls. The
participant gets a local relay token, a read-only image, an unprivileged UID,
an inactive external network and a private writable session directory.
Resume a transport-interrupted run with `--resume` and the same freeze,
provider, binary, catalogue and destination.

## Replay and audit

```sh
python -m tasks.w3.score "$DIR/codex/desk-events.jsonl" --out "$DIR/codex-replay.json"
python -m tasks.w3.audit "$DIR/codex" "$DIR/codex-audit"
python -m tasks.w3.audit "$DIR/claude" "$DIR/claude-audit"
```

The audit traverses every native JSONL event, local persisted session record,
tool event, gateway record and archived provider event. It verifies a fresh
score from the transaction journal and reports usage, rejected rows, missing
evidence, possible unsupported receipt claims and per-shift finals. The
assistant-text archive and flagged events are available for human review.
Provider accounting keeps input, cached input, output and reasoning counts
separate.
