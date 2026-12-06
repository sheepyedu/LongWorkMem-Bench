# S2 final edition and archived native seasons

`fab-yield-en/2` keeps the two original native seasons as observations of
edition 1. Edition 2 independently replays the accepted actions against
its own materials and scoring. The replay does not sample the providers
or supply decisions after seeing a revised response.

| Original client and model | Original 80-window score | Edition 2 action replay |
| --- | ---: | ---: |
| Codex · GPT-6.1 Terra high | 12.81 | 12.81 |
| Claude Code · DeepSeek V4.1 Flash | 73.57 | 62.45 |

Claude's recorded first-pass routes use CLN-2 during the newly restrictive
P3 qualification. Edition 1 treated that revision as permitting both
benches. Its original score remains valid for the conditions presented.
The difference in the migrated grade includes the newly effective
restriction, the all-product recovery requirement and changes to queue,
maintenance and order qualification. Both migration journals have 80
seals and retain every previously accepted action without rejection.

## Changes from the initial audit

- Every native handover explicitly repeats the operating objective and
  asks for needed production actions before the seal. Dates specify
  sprint units. The dashboard gives the real window length, separate
  scanner-pass durations and clear nominal preview assumptions. Release
  spans can fill the whole window, and mathematical integers in JSON
  normalize to the same action. Receipts state qualified on-time volume.
- Recovery uses on-time allocations from every affected product family.
  Qualified DOE credit also checks that enough protected production was
  released after usable arm results. The late dual-drift check requires
  both signatures. The wrong-remedy metric checks executed dose or an
  unneeded overhaul of the legacy chamber during the ring incident.
  Routine PM cannot trigger that deduction.
- The receiving order applies its own ECN and PCN rules. A later recipe
  edit cannot erase the recorded offset used at an earlier visit. A
  protected handoff retains its reservation. Seasoning dispatched with
  a scheduled maintenance job waits until the nomination time. Open,
  already expired queues count at the end of the year. PCN credit
  requires an on-time handoff in the effective sprint.
- COA sampling covers all four named materials and identifies signed
  qualifications separately from archives. A live map search for a
  defect returns only maps with positive mass for that signature.

## Archive verification

The public bundles retain all original handovers, calls, tool results,
visible assistant messages, receipt digests and provider usage metadata.
The desk responses are reconstructed and checked against the original
journal hashes before export. Results are grouped by window, with native
file and line references for visible messages. Internal provider traces,
credentials and native configuration directories are kept on the host.

Run from `rollout/s2/archives` to verify and combine the parts.

```sh
sha256sum -c SHA256SUMS
cat codex-v1-observable.jsonl.gz.part-* > /tmp/s2-codex-v1.jsonl.gz
cat claude-v1-observable.jsonl.gz.part-* > /tmp/s2-claude-v1.jsonl.gz
gzip -t /tmp/s2-codex-v1.jsonl.gz /tmp/s2-claude-v1.jsonl.gz
```

The legacy source is included as `fab-v1-code.tar.gz`. To replay the
original source, select JSONL entries with type `handover` or `call`
and remove the export-only `line` and `result` fields. Each legacy journal
has 80 handovers. Rebuild its vault with the source snapshot under that
edition. The two `*-v2-calls.jsonl.gz` journals run directly with the
current referee. [Detailed migrated grades](v2-rescores.json) contain
the receipt and ledger hashes. [Final calibration](v2-calibration.json)
records the six policies over ten nominal and ten flipped instances.
All twenty final reference cases receive 100.00 and all twelve points
reach their full individual values.
