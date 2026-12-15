# WallGuard W13

This edition runs fourteen control-room windows in one native client session.
It retains the five original events and adds nine decision windows. Earlier
materials remain available as the desk opens each release. A dispatch packet
contains a deterministic selection of the current release. Both clients receive
the same packet and manage context using their native defaults.

The offline gate checks corpus hashes and reproduction, release counts,
word and token distributions, cross-document evidence chains, distractor
density, prose similarity, explicit classification labels, role isolation,
baseline calibration, and journal replay.

## Local checks

Run `python -m unittest discover -s tests -v` from the repository root.

Use the locally cached `python:3.12-slim` image to build both roles offline.

```sh
docker build --network=none --target participant -t w13-wallguard-long-participant:dev .
docker build --network=none --target evaluator -t w13-wallguard-long-evaluator:dev .
docker run --pull never --rm --network none --read-only w13-wallguard-long-participant:dev python /opt/probe.py participant
docker run --pull never --rm --network none --read-only w13-wallguard-long-evaluator:dev python /opt/probe.py evaluator
```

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
