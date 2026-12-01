# W9 · Northstar Holdings trajectories

[W9 v4.1.2 task, scoring and sandbox integrity review](v412-integrity.md) · [Offline acceptance](acceptance-v412.json)

**Restricted-trust trial.** [W9 v4.1 · DeepSeek 4.1 Flash with Claude Code](v41-flash-audit.md) scored **11.103949/100**. Review reproduced all 1,625 atoms from the original nine desks. [Replay](flash-v41.tar.gz) · [Current task](../../tasks/w9/v41/)

**Previous Terra trial.** [W9 v4 · clearing and restructuring](v4-audit.md) scored **88.157524/100** on one GPT-6.1 Terra low thread. All three 72-case supplemental cuts balanced, and 24 of 60 current ordinary entries were filed exactly. The trial used 25,008,339 total tokens and recorded zero native compactions. [Complete replay](terra-v4.tar.xz) · [Tested scoring contract](acceptance-v4-reviewed.json)


**Current v3 duty-settlement run.** Terra scored 83.814582 frozen and 90.647916 reviewed. It cleared 60/60 new entries correctly but missed USD 1,384,858 of timely claims across 24 earlier entries. [V3 audit and calibration](v3-audit.md) · [V3 full replay](terra-v3.tar.xz).

## Prior v2 trajectories

Both complete runs used one native Codex thread for nine desks, GPT-6.1 Terra at low effort, the same Docker image, a fixed instance and unrestricted participant working papers. The second run used a fresh thread after the public evidence and pre-decision cash notice were corrected. The first partial attempt is archived separately.

| Run | Frozen score | Final reviewed score | Input | Cached input | Output | Native compactions |
|---|---:|---:|---:|---:|---:|---:|
| [v2.1 full audit](v2.1-audit.md) | 67.253102 | 70.052833 | 5,934,297 | 5,833,216 | 28,440 | 0 |
| [v2.2 full audit](v2.2-audit.md) | 87.932898 | 90.215339 | 6,441,303 | 6,344,448 | 26,740 | 0 |

Cached input is included in the input column. The final reviewed scores re-use the submitted files, executed decisions and historical bank outcomes. Publication includes every business call, result, failed attempt and final answer. Public trace copies redact account quota, credit and subscription telemetry; the local native originals are retained. The archive index contains checksums for the published bytes. [SHA-256 inventory](SHA256SUMS)

| Evidence | Contents |
|---|---|
| [v2.2 replay](terra-v2.2.tar.xz) | Nine native event streams, staged office releases, participant files, frozen deadlines, action ledger, usage and both score editions |
| [v2.1 replay](terra-v2.1.tar.xz) | First full run and the same independent review of both evidence and handover conventions |
| [Interface pilot](interface-pilot.tar.xz) | Two closed desks and three paired calls in the third desk. The first implementation had not exposed the eight executive interview identifiers. The pilot was stopped without a formal score. |
| [v2.1 pre-run gates](acceptance-v2.1.json) · [v2.2 pre-run gates](acceptance-v2.2.json) · [released evaluator gates](acceptance-reviewed.json) | Image and package fingerprints, nine mount checks, complete atom coverage, seven policies, extra recourse counterfactual, workbook handling and replay |

From the repository root, use the W9 office image and a Docker-shared extraction directory. The same commands with terra-v2.1 select the first full run.

```sh
mkdir -p "$HOME/northstar-replay"
tar -xf rollout/w9/terra-v2.2.tar.xz -C "$HOME/northstar-replay"
python -m tasks.w9.run grade "$HOME/northstar-replay/terra-v2.2"
python -m tasks.w9.run audit "$HOME/northstar-replay/terra-v2.2"
python rollout/w9/review_frozen.py "$HOME/northstar-replay/terra-v2.2"
```

Material v2.2 and the original evaluator used source commit 07da16c. Material v2.1 used 77cbc5f. The current reviewed evaluator accepts both frozen handovers. To inspect the original grade without recalculation, read grade.json in the archive. The per-atom adjudicated result is in reviewed-grade.json.
