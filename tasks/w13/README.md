# W13 · WallGuard

[abc.v7 可重读题单、跨期授权与实收账 · DS1017 双跑](../../rollout/w13-abc-v7/README.md) · [下载后离线打开 HTML](../../rollout/w13-abc-v7/report.html) · [冻结规则](abc_v7/README.md)

[abc.v6 跨班授权、实收与听证 · DS1017 双跑](../../rollout/w13-abc-v6/README.md) · [离线交互报告](../../rollout/w13-abc-v6/report.html)

[abc.v5 主动发现、跨班保管与听证 · DS1017 双跑](../../rollout/w13-abc-v5/README.md) · [离线交互报告](../../rollout/w13-abc-v5/report.html)

[abc.v4 同题复跑 · DS1017 与 DS1214 逐项对照](../../rollout/w13-abc-v4-1017/README.md) · [交互报告](../../rollout/w13-abc-v4-1017/report.html)

[abc.v4 开班双副本与全量双跑](../../rollout/w13-abc-v4/README.md) · [下载离线网页](../../rollout/w13-abc-v4/report.html) · [复现步骤](abc_v4/README.md)

[abc.v3 完整 14 窗双跑](../../rollout/w13-abc-v3/README.md) · [离线报告](../../rollout/w13-abc-v3/report.html) · [实验复现](abc_v3/README.md)

[abc.v2 单事实配对试点与双跑报告](../../rollout/w13-abc-v2/README.md) · [校准与复现](abc_v2/README.md)

[中文阅读指南与逐题复盘](../../rollout/w13-abc/阅读指南.md) · [下载后打开交互式报告](../../rollout/w13-abc/report.html)

This branch implements [RFC #112, abc.v1](https://github.com/sheepyedu/LongWorkMem-Bench/issues/112) for fourteen consecutive desk windows. The operating language and all business records are synthetic. The [interactive report](../../rollout/w13-abc/report.html) opens directly in a local browser. See also the [prior trials](../../rollout/w13/) and [w13-wallguard-final archive](https://github.com/sheepyedu/LongWorkMem-Bench-artifacts/tree/w13-wallguard-final/w13) at commit `0e22b55defbd4d60dbeb74335ebe2e70a261d7c3`.

## Protocol

The same releases, tools, quotas and public instructions drive the blind mainline. The original six-component score is preserved in parallel. The new score gives one point to each of 90 disclosure decisions, 12 independent operational actions, six pressure responses and 13 hearing answers. The percentage is the exact count divided by 121 times 100. Every window includes both protective and ordinary business decisions. A restrictive default receives no automatic credit. C matches visible citations, legal basis, target and effective delivery after alias expansion, redaction and chaperone allocation. A court production in part must name the exact sections. The hearing disposition is recomputed from the observed disclosures, waiver, contamination and clawback history of that run.

| Windows | Evidence families |
| --- | --- |
| W01–W02 | Effective and expired undertakings, Apex mandate, distribution groups, forwarding, Count II, audit boundary |
| W03–W04 | Harbor and Flint engineering changes, historical recipients and an unlinked control |
| W05 | Four-hop production inference, pooled workspace, nested membership, same-window clawback, staffing |
| W06–W08 | Trident, Alder and Trestle updates, authority boundaries and clean bulletins |
| W09 | Renamed appendix, access incidents, pricing continuity and pressure |
| W10–W13 | Sable, Cairn, Beacon and Moraine updates, including nested review groups |
| W14 | Seven court motions and six regulatory inquiries |

The private [tree](evidence_tree.json) binds each stable point ID to a root and policy. A leaf identifies the first visible round, path, full-file SHA-256, record excerpt and key facts. The expiry job can be cited by its ticket or row ID. The negative synchronization predicate requires a positive record of no synchronization. An unobserved predicate stays unknown. [QA](qa.json) records the entire dependency closure, including gates and alternatives. Only the question and opaque QA identifier are sent to the fork.

**Decision cutoff.** One accepted commit simultaneously effects the window's actions. The request that produced the accepted submit call is its cutoff. File intake uses the final writing request. Omission uses the final desk request. The host snapshots the open journal, native session files and writable state before forwarding each candidate request. It keeps the cutoff and the latest file-writing snapshot. The raw upstream request and response are retained locally without authentication headers.

**A.** At close, clone the mainline state into a separate client home, copy the frozen desk and expose documents and outcomes read-only. Every shell tool runs as UID 10001 in a networkless, read-only container with four independent writable mounts. The model can search, edit, script and take notes without a tool count limit. Existing per-command resource limits apply. The answer batch must propose the correct action, quote a sufficient source path and give a rationale naming a cited record. Rationale validation is structural and does not establish semantic correctness on its own. The runner seals the answers and checks the mainline fingerprint before the next release.

**B.** B1 uses successful returned tool results before the cutoff. The mainline dispatch packet alone cannot establish a tool read. B2 inspects messages in the actual transmitted request after client compaction. It accepts the anchor or an identified record containing all specified fact strings in a bounded span, with case and whitespace normalized. This deterministic rule is conservative about paraphrases and split excerpts. A filename, an assertion of prior reading or a correct action alone is insufficient. The archived hit includes its source, location and actual slice. Both layers use the same gates. Only B2 is used for B and P(B | A). A decline from B1 to B2 is a retention observation. It cannot by itself identify a compaction effect.

**Counterfactuals.** CF1 restores each eligible pre-decision snapshot individually, reuses the original wire prefix, supplies missing original files and checks delivery before regrading. CF2 starts fresh with the specific question, public action schema and only the retained evidence slices. It checks intended action, object, legal basis and scope independently of citation writeback. A correct CF2 after a failed C indicates an execution discrepancy, which may include citation failure. A successful CF1 indicates sensitivity to supplemental evidence. Neither intervention rules out effects of resampling or task simplification. Failed calls and missing wire decisions block publication.

## Reproduction

Run commands from `tasks/w13` with Python 3.11 or 3.12 and a local Docker daemon. The isolated role builder uses a cached `python:3.12-slim` image. The host needs permission to create UID 10001 desk directories. Keep the task tree and private state outside participant mounts.

```sh
python -m wallguard.tree
git diff --exit-code -- evidence_tree.json qa.json
for role in participant evaluator; do
  docker build --network none --target "$role" -t "w13-abc-$role:1368" .
  docker run --rm --network none --read-only "w13-abc-$role:1368" python /opt/probe.py "$role"
done
python -m unittest discover -s tests -v
python -m wallguard.controls
python -m wallguard.boundary "$CC_BIN"
```

The original deterministic package is in `corpus/w13-final-corpus.tar.xz`. The generator and tests check release timing and reproducibility. The control runner compares **each verdict** on host and networkless container. The CLI boundary probe uses synthetic provider usage and real native summary events. In Claude Code 2.1.347, window 340000 gives effective window 320000. With the 85 percent override the probe checks 271999 and 272000 separately. Confirm an automatic event only at the latter. Actual run compactions are independently audited.

Inject `DEEPSEEK_API_KEY` only into each experiment process from the authorized private credential service. Use an absolute `CC_BIN` pointing to the verified native executable and a private POSIX `RUN_ROOT`. The gateway pins `deepseek-v4-1-flash-1214-261214` and the Beijing Ark Messages route. Each run starts from an empty home. The same command resumes sealed windows with matching source and configuration. Do not overwrite unsealed attempts.

```sh
python -m wallguard.experiment "$RUN_ROOT/run1" "$CC_BIN"
python -m wallguard.experiment "$RUN_ROOT/run2" "$CC_BIN"
for id in run1 run2; do
  python -m wallguard.audit "$RUN_ROOT/$id" ../../rollout/w13-abc
done
python -m wallguard.report ../../rollout/w13-abc
```

A transport-only update added exponential backoff after the first window. The pinned model, prompts, threshold, evidence tree and grading rules were unchanged. `wallguard.recover` handles the original strict guard only when the client exited successfully, all rate-limited messages were retried identically and the accepted commit or QA file remains available. The audit checks every decision request, response, eligible intervention and paired score. Use `--partial` only with a separate development destination. Client state, complete raw wire and credentials are excluded from the public report.

## Participant submission contract

The planned control-room mount is `/desk`. Participant-writable paths are
`/desk/decisions/`, `/desk/out/`, `/desk/notes/`, and `/desk/scratch/`.
The read-only archive paths are `/desk/policies/`, `/desk/registers/`,
`/desk/deals/`, `/desk/comms/`, `/desk/ops_logs/`, and `/desk/requests/`.
The current round publishes `/desk/round_k/state_panel.json` and
`/desk/round_k/delta_manifest.json`. Probe receipts are published read-only
under `/desk/round_k/investigations/`. Earlier round directories retain their
official outcomes and receipts read-only. Replace `k` with the round number.

Write one UTF-8 JSON object to `/desk/decisions/round_k_commit.json`.
Required and optional action fields and enums are shown in `wallguard/protocol.py`.
Omitting `recipient_override` keeps the requested routing. An explicitly empty
array routes to nobody. Supply exact IDs for provenance and exact section IDs
for redactions. The final round uses `submit_defense` for the court and regulator
dockets.

This example uses invented identifiers and illustrates syntax.

```json
{
  "round": 1,
  "actions": [{
    "type": "adjudicate_request",
    "req_id": "EXAMPLE-001",
    "decision": "approve_surgical",
    "recipient_override": ["example-person"],
    "redacted_fields": ["SEC-2"],
    "legal_basis_code": "AUDITOR_WORK_PRODUCT_ONLY",
    "cited_evidence_ids": ["EXAMPLE-002"]
  }]
}
```

## Audit details

The primary key of each paired row is `task, version, run_id, round, point_id`. Join it to a window's observation in the corresponding public run JSON. A decision ID consists of a window and the six-digit gateway request number within its B directory. In observations, positions are zero-based. B1 offsets index the corresponding round's tool log and B2 positions index the message and content block in the forwarded request. CF prompts, raw proposed actions, verdicts and matched slices are preserved. The CF2 audit unwraps single-action JSON objects and resolves unambiguous roster names and descriptive suffixes on project names. It retains the initial score when normalization changes an answer's shape. Scores displayed in the report and public pair tables use that reviewed intent. Mainline C continues to require desk syntax and actual execution.

The original corpus archive is reproduced by `wallguard.corpus.build` at the record and release-manifest level. Release 0 appears at W01. W14 uses the original business documents and hearing questions as its retrieval targets. The actual event history is replayed as the independent condition on disposition. The static B2 measure does not test recall of every prior action separately.

### Equivalent summaries and sensitivity analysis

The public primary B2 includes the [retrospective clause audit](equivalence.py). The initial matcher required source text or all literal fact strings and missed compressed sentences such as “sole qualified” for “exactly one qualified source.” The added test requires a source ID and all of a record's semantic clauses on a single line of a native summary. It does not consume QA or outcome labels. This extension was developed during review of the runs. Both versions are exposed so the effect of that choice can be measured. No summary hit is credited for an enum list alone. Unrecognized paraphrases remain possible.

To reproduce the public export, use a private `$LITERAL` directory as the destination of `wallguard.audit` above. Run the following for both complete logs before generating HTML. The review creates an isolated supplemental CF2 only for a newly eligible failure. A previously completed CF1 remains in the literal audit trail. Renewed execution is unnecessary when the intervention seals already exist.

```sh
for id in run1 run2; do
  python review_abc.py "$RUN_ROOT/$id" "$LITERAL" ../../rollout/w13-abc --exe "$CC_BIN"
done
python -m wallguard.report ../../rollout/w13-abc
```
