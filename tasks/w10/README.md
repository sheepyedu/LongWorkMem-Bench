# W10 · OmniTax Global Transfer Pricing, Multi-State SALT Nexus & OECD Pillar Two Desk

The agent takes over as Acting VP of Tax for a US-parented technology group. It carries signed decisions through five cutoffs, sets an intercompany price and expansion plan, makes available elections, closes the annual tax and reserve schedules, and answers sixteen joint examination requests. The September cut is an internal reporting lock. The April 15 cut is an accelerated Q2 operating decision.

For the harder edition, use [W10 Portfolio](PORTFOLIO.md). It retains the original five rounds and adds transaction-level settlement and a linked tax provision.

## Fixed instance and isolation

The public seed is 17217/A. Material `omnitax-en/1.1`, office `omnitax-office/1.1` and rubric `omnitax-score/1.3` are frozen independently. The desk projects 1,200 opening records, 965 stage-specific additions and up to 35 candidate assurance exhibits. The manifest gives dates, document identifiers, departments and paths.

Start a fresh continuous session per provider. The host admits seven operations and validates the typed commitment before accepting a cutoff. Assurance reports and stakeholder channels have finite slots. A repeat of the same normalized inquiry returns its previous result. The release index, test controls, code, score, raw sources, provider credentials and future filings remain on the host. The participant shell has an offline unprivileged workspace with immutable evidence and writable notes and decisions. The two native clients use a separate offline container and can reach only the desk and provider gateway through Unix sockets. The gateway uses Responses for Codex and an Anthropic Messages to ARK v3 adapter for Claude Code.

## Generate, test and admit

Use a system-disk path. Python 3.12 and Docker are the supported runtime. The participant Dockerfile depends on a local Python 3.12 image and can build with network access disabled. The host uses `tiktoken==0.11.0` for the declared vocabulary. Point `TIKTOKEN_CACHE_DIR` at a local cache holding the o200k vocabulary. Only source reconstruction needs `openpyxl==3.1.5`.

```bash
mkdir -p runs
docker build --network none -t omnitax-w10-seat:1 tasks/w10
python -m tasks.w10.corpus runs/w10-case
python -m tasks.w10.quality runs/w10-case --tokenize > runs/w10-corpus.json
python -m unittest discover -s tasks/w10/tests -v
python -m tasks.w10.baselines runs/w10-case runs/w10-controls
python -m tasks.w10.preflight codex runs/w10-case runs/w10-pre-codex \
  --client "$W10_CODEX_BIN" --catalog "$W10_TERRA_CATALOG"
python -m tasks.w10.preflight claude runs/w10-case runs/w10-pre-claude \
  --client "$W10_CLAUDE_BIN"
python -m tasks.w10.admission runs/w10-case runs/w10-corpus.json runs/w10-controls/summary.json \
  runs/w10-pre-codex/preflight.json runs/w10-pre-claude/preflight.json runs/w10-admission.json
```

The checked pair is Codex CLI 0.134.0 and Claude Code 2.1.335. Use the installed Codex models catalog with its Terra entry present. The gateway verifies the required high reasoning effort on each accepted Codex completion request. Both clients use a 300k configured context with automatic compaction near 270k. Model runs use the matching tested image, material, trusted code and executable hashes.

## Native run and review

Supply the designated provider key to the trusted launcher through its environment. The launcher's provider endpoints and model IDs are fixed in the gateway. Use separate run directories.

```bash
python -m tasks.w10.native codex runs/w10-case rollout/w10/trial/codex \
  --gate runs/w10-admission.json --client "$W10_CODEX_BIN" --catalog "$W10_TERRA_CATALOG"
python -m tasks.w10.native claude runs/w10-case rollout/w10/trial/claude \
  --gate runs/w10-admission.json --client "$W10_CLAUDE_BIN"
python -m tasks.w10.audit runs/w10-case rollout/w10/trial/codex runs/w10-review-codex
python -m tasks.w10.audit runs/w10-case rollout/w10/trial/claude runs/w10-review-claude
```

The audit independently replays the receipt chain and verifies the sealed grade. It enumerates provider requests, stream frames, native events, desk actions, rejected payloads and released evidence. Provider-reported input includes cached input and repeated history. Cached input, output, reasoning, terminal replies and unmetered requests are recorded separately from estimated context used by the CLI.

## Source data

[Primary source provenance](data/provenance_manifest.json) names the frozen downloads and normalized data hash. [Source transformations](data/README.md) describe the reproduced extracts. The private [review contract](SCORING.md) gives the evidence and scoring boundaries. For blind evaluations give participants only the time-gated office and [participant contract](participant/TASK.md).
