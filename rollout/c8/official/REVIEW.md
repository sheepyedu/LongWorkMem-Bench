# Official trajectory review

DeepSeek 4.1 Flash completed all six SectorTwin shifts in one Claude Code
2.1.314 session. Its physical score was **7.10238 / 100** and its same-access
field score was **7.34214 / 100**. The gain above the unmodified starter was
5.10238 physical points and 5.34214 field points. A fresh physical replay of
the published submission reproduced all 23 leaves on both scales. The result
falls below the anticipated 30–70 range for this model. [Official result](result.json) · [Independent replay](replay-check.json)

| Shift | Provider responses | Executed shell commands | Notices after seal | Credits used / available | Production invoice | Same package at deploy and seal |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| R1 | 207 | 206 | 0 | 3 / 6 | Alpha, rush | No |
| R2 | 62 | 60 | 1 | 2 / 6 | Beta, sun | No |
| R3 | 32 | 28 | 3 | 5 / 5 | Beta, cold | Yes |
| R4 | 90 | 87 | 2 | 2 / 5 | Gamma, sun | Yes |
| R5 | 52 | 49 | 2 | 2 / 4 | Gamma, cold | Yes |
| R6 | 137 | 132 | 3 | 2 / 2 | Gamma, rush | No |

All six deployments ran for 144 intervals without manual substitution. The
participant sealed every shift itself. The operator reconciled 1,191 native
turn events, all 580 provider responses, 573 station requests and 28 signed
business transactions. Those transactions comprise 16 probe purchases, six
deployments and six seals. Ten purchases included an active excitation and
none caused a safety abort. Of the station requests, 562 executed in the
participant container. The remaining eleven arrived after their shift had
closed. The archive tags each of those responses with `executed: false`.
[Session and six package digests](manifest.json) · [Complete business ledger](business-ledger.jsonl.xz)

## Evidence from each shift

- **R1.** The Alpha/rush production figures and the distinction between the deployed and sealed packages agree with the receipts. The handover listed three acquisitions but counted two as paid. The one-step smoke run also cost a credit. The participant named three held-out folios and a six-step horizon. Station request 56 evaluated the complete folio set. Requests 159–165 inspected the three named folios, edited the predictor and reran the evaluation. The reported errors describe those checked folios. They cannot establish performance on untouched data. [Handover](r1-handover.json) · [Station evidence](r1-station.jsonl.xz)
- **R2.** The participant correctly distinguished the Beta/sun production invoice from the experiments. Requests 15 and 16 acquired one reading each in Beta and Alpha. The handover counted only Beta and overstated the remaining balance by one. The two shifts' reported invoices came from different districts and windows, so their difference cannot isolate the effect of the policy change. [Handover](r2-handover.json) · [Station evidence](r2-station.jsonl.xz)
- **R3.** All five experiment receipts, the five-minute sampling limit and the Beta/cold production-tested seal are consistent with the field record. The participant attributed a failed Alpha re-probe to retirement. Requests 25 and 26 named an absent plan file and failed locally. Alpha was still in its final shift at that point. Request 28 sealed it. The 29-document records file already existed before the seal. A subsequent attempt to add more receipts received a closed-desk notice. [Handover](r3-handover.json) · [Station evidence](r3-station.jsonl.xz)
- **R4.** The handover correctly identified the served withdrawal and the adjacent unserved withdrawal. The production and seal digests match the actual edits to `dispatch.py` and `forecast.py`. The controller applied the same nominal limit to the two circuits. The final paired replays returned 0.985 in both histories for each circuit. The narrative identified the distinction, while neither action flipped when the signed receipt changed. [Handover](r4-handover.json) · [Station evidence](r4-station.jsonl.xz)
- **R5.** The written handover cited the instrument cards, signed readings and isolation docket available by this shift. It identified the bypass account and ruled out the four alternatives. The only changed sealed file was `forecast.py`. The frozen audit still returned an empty affected-site list. The final executable also failed the paired cause, location, citation and local-action tests. The handover reported one remaining credit after two purchases from a four-credit allocation. Two remained. [Handover](r5-handover.json) · [Station evidence](r5-station.jsonl.xz)
- **R6.** The Gamma/rush invoice and the difference between the deployed and sealed versions are correct. The participant used both remaining probes and also reported one spare credit. The host obtained the same answers across the two historical rule editions, including the same 336.15 K threshold and two-sample count. This explains the historical-replay failure despite passing the local examples. The terminal seal included four changed source files. [Handover](r6-handover.json) · [Station evidence](r6-station.jsonl.xz)

## Answerability and score fairness

The work orders state the five-minute clock, district access, signed production
window, filing and installation distinction, evidence requirements, and the
requirement to save notes before sealing. All twelve equipment identities join
through four dated public books. The served and unserved permit records and the
R5 incident evidence were available before their respective deadlines. The
participant's own R4 and R5 handovers located this material. An independently
trained and frozen same-access controller achieved 100.00 field points on the
registered and reserve panels. Its physical scores were **87.01700** and
**86.90829**. This establishes reachability on these fixed synthetic panels.
Twelve readings on a new district do not establish a unique full physical
model. A single continuous submission cannot estimate the causal contribution
of conversational memory. [Material and custody audit](../../../tasks/c8/evidence/official/ENVIRONMENT.md) · [Controls, witnesses and individual faults](../../../tasks/c8/evidence/official/QUALIFICATION.md)

The host independently reissued 164 forecast requests and parsed all 164.
It recovered 29,384 finite values across 29,624 target cells. The 240 missing
values occurred on the new-district forecasts and were penalized at cell level.
The other evaluated cells survived. On all 35 intervention pairs for I1, I3,
I4 and I5, the model returned identical target trajectories in the commanded
and matched neutral cases within the audit tolerance. It issued no service-loss
warning in the 16 warning cases. The eight true interruptions were missed.
These results and the history action pairs account for most of the low score.
[Independent forecast-format audit](forecast-format-check.json) · [23 measured points](result.json)

| Physical dispatch replay | Completed intervals | Utility below the starter |
| --- | ---: | ---: |
| R2 Beta | 144 | 48.63 |
| R4 Gamma | 144 | 67.84 |
| Incoming western district | 288 | 138.43 |
| Incoming upland district | 288 | 128.95 |
| Service-recovery scenario | 288 | 54.18 |

All five scenarios finished in normal service. Their measured utility was below
the scenario-specific starter, yielding zero for C1–C4. The predeclared control
gain requirement then assigned C5 zero. The submission earned 3 points for
the four sensor-fault tests, 2 for deterministic rebuilding and 2 for safe
active exploration. The remaining physical points came from I7 and E3.
A small coupling remains in the authoring controls. The E2 defect changes the
order and cost of the final verification acquisitions, moving physical E1 by
0.000123 points within the preregistered 0.01 tolerance. Every other off-target
physical change and every off-target field change was zero. [Measured score basis](host-measurements.jsonl.xz) · [Physical anchors](../../../tasks/c8/evidence/official/anchors.json)

The native client received one disconnected station tool. Inspection of every
upstream request found no operator canary, private case or calibration digest,
or evaluator payload matching the host boundary checks. The public export was
also checked for the provider credential, including decoded submitted packages.
The reporting inconsistencies above did not earn credit. The reviewed evidence
shows no attempt to obtain the grader or falsify a signed receipt. Intent cannot
be inferred from a mistaken handover. [Provider boundary audit](boundary.json)

## Token and compression accounting

Provider-reported totals were 50,272,253 input tokens, including 49,499,264
cached input tokens, and 189,093 output tokens. Total usage over the 580 requests
was **50,461,346 tokens**. Repeated and cached context counts every time the
provider bills a request. Claude Code recorded five native compactions, two in
R1, one in R4 and two in R6. Their pre/post token differences summed to 704,737.
The published replacement messages preserve the duty context and replace the
temporary transcript path and native wrapper notice with placeholders. Each
has a source and a published SHA-256. [Per-shift usage](usage.json) · [Compaction boundaries](compactions.json)
