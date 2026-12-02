# Crossport 5.4 · standing home-tug service

Pass `--edition 5.4` to reproduce this material. Every open wave has an ordinary home tug even if the treasury buys no pilot or relief. Material 5.4 states this in the contract, the installed counter guide and each work order. At the public browser desk, the current forecast follows the normal staged-charter check. A second visit supplies an empty charter map and reports how many ordinary movements the submitted program actually proposes. Both visits use the real open bookings and the submitted ES module. The operator hands off the program while the current browser results are provisional. The host then draws the realised weather, closes the accounts and gives the east port’s signed figures to the next shift. [Dated handoff wording](../v541/) · [Current launch](../v55/)

The fixed booking sheets, both customer histories, per-voyage scoring 5.2, nine cutoffs, charter prices, private mandatory port pairs and all amendment cases are shared with material 5.3. The wire packet keeps its 5.3 schema. The host enrollment records the 5.4 material hash separately. The rubric, scores, reference and alternative desk remain on the host. [Operating rules and full scoring procedure](../v53/)

```sh
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.4
python -m tasks.c4.codex /shared/c4/terra-01 --edition 5.4 --effort medium
python -m tasks.c4.run /shared/c4/deepseek --edition 5.4 --model deepseek
python -m tasks.c4.run /shared/c4/qwen --edition 5.4 --model qwen
python -m tasks.c4.grade /shared/c4/terra-01 /shared/c4/independent --scoring 5.2
python -m tasks.c4.codex_audit /shared/c4/terra-01 /shared/c4/native-audit.json
python -m tasks.c4.v52.audit /shared/c4/deepseek /shared/c4/deepseek-inspection
python -m tasks.c4.v52.audit /shared/c4/qwen /shared/c4/qwen-inspection
python -m tasks.c4.v54.ordinary /shared/c4/terra-01 /shared/c4/ordinary-01
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.4
python -m tasks.c4.v5.reference /shared/c4/starter starter --edition 5.4
python -m tasks.c4.v52.formats /shared/c4/reference /shared/c4/format-controls
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/amendments
python -m tasks.c4.v53.amendments /shared/c4/reference /shared/c4/charters --programs /shared/c4/terra-0{1,2,3,4,5}
python -m tasks.c4.v5.scorecard /shared/c4/cohort.json /shared/c4/terra-0{1,2,3,4,5}
```

The reference, the starter and all five independent sessions use fresh destinations. Each published `history[day]` carries exactly the two amounts `[asFiled, restated]`. The submitted application can expose an additional voyage ledger in a separate field. The CC audit reports correctly computed amounts with extra tuple items separately from wrong amounts, malformed records and missing books. A matched handover requires a 5.4 parent and retains its verified fifth close. Pass `--handover-from /shared/c4/terra-01` with a fresh destination. Both Claude Code seats start with a 180,000-token compaction window. The raw model conversations, provider evidence and browser submissions stay in the experiment archive. [Commissioning controls and blind cohorts](../../../rollout/c4/crossport-53.md)

## Resume after the host stops during a Claude Code release

On the host, preserve the stopped run, including its workspace, partial turn stream, provider records and native project transcript. Keep a copy of the running manifest before recording the stop as an error. Place the native session JSONL in the stopped run’s `native/` directory under its original session UUID and preserve its tool-result files. Use a fresh destination and the original model and compaction window.

```sh
python -m tasks.c4.v52.claude /shared/c4/qwen-resumed --edition 5.4 --model qwen --compact-window 180000 --host-interruption --resume-from /shared/c4/qwen-stopped
python -m tasks.c4.v52.audit /shared/c4/qwen-resumed /shared/c4/qwen-resumed-inspection
```

The launcher verifies the signed prefix, the open work order, the session transcript, the image and edition. It resumes that session with the original workspace and a neutral continuation message. The host preserves each interruption and counts all recorded requests across the invocations. A tool request interrupted before its return is matched to the original provider response. A gateway request with no response at the time of the stop has unknown usage. Executed calls require matching desk receipts.

The two enrolled CC trials include the signed port choices, the provider token receipts, all eighteen handoff checks and the Qwen interruption records at R8 and R9. [5.4 Claude Code audit](../../../rollout/c4/crossport-54-cc.md)
