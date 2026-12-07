# AeroCore-3D 1.2 release review

## Scoring and work orders

- Wing pressure and shock comparisons now use fixed sets of chord cuts. A
  missing cut loses its own contribution, and the remaining curves are
  compared over matching chord coordinates. The public command exposes
  the six authorized curves.
- The auxiliary Armaly run uses the published Re 397 operating point.
  The main Re 648 comparison uses its own streamwise and spanwise
  coordinates and LDV profiles. Their input decks open with R3. The second
  Enayet inlet and its observations open with R2.
- The final intake verifies the source digest against the R6 seal. The
  restart check advances all five earlier fields and verifies their trace
  prefix and opaque sections. The no-step comparison accepts harmless
  face reordering when the corresponding oriented fluxes agree.
- The regression check reads saved public fields and compares curves as
  well as integrated quantities. Fine-grid pressure comparisons use a
  scale consistent with the small bend pressure difference.
- CPU credit requires a usable case result, timed execution and the
  relevant work history. The evaluator checks actual concurrent work for
  the parallel witness. The two R5 hypotheses are checked against paired
  controls and measured work. Shock retention uses the earlier wing field
  and the low-Mach withdrawal uses circulation and conservation evidence.

## Read-through of the two continuous runs

The audit indexed and verified 38,472 native stream, tool and provider
records against their saved bytes. It reviewed 70 distinct assistant
messages and checked their claims against the tool receipts and sealed
fields. Both final builds were graded without a disqualification. The
participant streams passed the private-material scan. The credential match
check traced nine pattern alerts to one encrypted continuation string and
returned zero credential matches.

| Location | Observation |
| --- | --- |
| Codex R2 report | It treated the rig's successful seal as agreement with the LDV and pressure data. The public receipt certified an admissible field and returned measured quantities. The new work orders state what the seal certifies. |
| Codex R3 native stream, original line 29 | It compared an Re 648 engineering trial with a Re 397 reattachment point. The paired inlet runs still supported retaining the signed inlet. The revised receipts carry Reynolds number and x/S units. |
| Codex R4 native stream, original line 122 | The rejected AMR field had renamed 78 unrefined original cells. The stored field reproduced the rejection. The new diagnostic names the parent and original-cell identity violation. |
| Codex R5 report | It called the R4 seed adapted. The archived seed contains 43,008 cells and zero refined children. It recovered the signed R2 pressure transfer by rereading the earlier archive before final intake. |
| Claude Code R1 native stream, original lines 175–186 | The participant tested the public field checker on altered scratch copies. The public checker reported the inconsistencies. The filed state came from the clean solver build. |
| Claude Code R2 tool ledger, original lines 19 and 28 | The two runs both used 650 steps and 24,651 cells. Linear iterations dropped and total CPU time rose. The participant reported the iteration reduction. |
| Claude Code R5 native stream, original line 246 | The wing optimization held 51,408 cells and 500 steps while reducing observed CPU usage from 83.47 to 34.00 core-seconds. The pressure curves still showed substantial experimental disagreement. The final low-Mach witness remained unmet. |
| Claude Code R6 native stream, original lines 118–122 | The reported five historical advances were backed by field checks. The handoff kept its repeatability claim at field level. The original trace bytes differed at rounding scale. |

The new scores are clean-room regrades of the two saved submissions. The
original numerical claims and original live grades remain tied to their
recorded material edition. See the [release notes](README.md) for both
score columns and the [evidence ledger](evidence.json) for versions, hashes and
validation outcomes.

## Release verification

All 42 unit tests and 13 offline admission checks passed. The
legal reference sealed all six releases and produced valid fields for all
eight principal cases. Its five historical advances, four disturbed inputs,
four sanitizer checks and eight leak checks passed. The starter scored
5.96/100. The reference scored 48.18/100 and its eight principal
solves took 397 seconds in aggregate. The proposed calibration
targets of 88 points and five minutes remain unmet.

AMD64 and QEMU ARM64 agreed on the eight short fields and cross-restarts.
Physical ARM64 timing remains unmeasured. The two native trajectories
give one measured run per client. Provider usage differed substantially
between the clients.
