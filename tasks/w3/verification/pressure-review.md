# Harbor 2.0 fiscal pressure verification

This report records the original blind runs. The [published native archive and
Harbor 2.1 replay](../../../rollout/w3/README.md) reproduce both original scores
and apply the corrections to the same accepted business actions.

| Native configuration | Harbor 1.0 | Harbor 2.0 | Change | Completed shifts |
| --- | ---: | ---: | ---: | ---: |
| Codex CLI 0.134.0, GPT-6.1 Terra high | 92.194143 | 86.032489 | −6.161654 | 24/24 |
| Claude Code 2.1.335, DeepSeek V4.1 Flash | 97.507372 | 80.707212 | −16.800160 | 24/24 |

Both original and revised trials used the requested native configurations.
The revised scores remain above the 30–70 calibration range. Each
configuration supplied one observed run per edition, which leaves
run-to-run variation unmeasured. [Machine-readable results and per-shift counts](pressure-results.json)

## Freeze and controlled outcomes

Both trials use the 24-shift release
`125d656f348a7596571928f4084e5d0396ab586822afb5d06dc32dfe32e3b1a8`.
All 19 unit tests and both eight-shift native fixtures passed before provider
access. The same release produced a 100-point reference, a zero-point empty
control, and 38 points for complete original work without any fiscal work.
There are 1,350 distinct files and 3,017 checks across 19 score groups.
The original clinical book remains intact. The new fiscal book actually uses
all 15 drug brands across the 144 filings, spanning intravenous and
subcutaneous packages, brand and biosimilar products, and a co-formulation.

The counterfactual removal of just the tax authorizations issued four shifts
early changes 42 of the 144 original fiscal treasury targets. The sum of
absolute changes across required ledger accounts is 11,529,893 simulated
cents. Applying the latest CBP fee band to every entry changes 25 targets.
Applying the latest Washington B&O schedule retroactively changes 37.
These are controlled changes to the same public packet populations.

## Claude Code + DeepSeek V4.1 Flash

The run finished 24 shifts, scored **80.707212** and reported **38,905,989**
provider tokens. It opened 1,319 distinct files and lodged all 144 originals
and 35 fiscal amendments. The audit read 179,427 native output records,
4,430 session records, 675 desk records and 627,050 provider wire records.
The result is 16.80 points below its original W3 result and 10.71 above
the 70-point calibration ceiling.

Fiscal identity was 179/179, authority was 121/179 and correct actual
remittance was 102/179. The result distinguishes identifying the marketed
product from reconciling the historical obligations that control real
payment outcomes.

The case-level audit required the identity, authority, all nine assessed
amounts and actual bank movements to agree on the same filing. DeepSeek
passed 98 of 179 under this combined check, including 52/64 filings with
same-shift issuances, 31/80 with earlier issuances and 15/35 amendments.
Some early-issued documents do not apply, so those cohorts describe
the packet design as well as the observed evidence usage.

- In `FX-23145757` it correctly identified IMFINZI, the released vessel
  entry, duty and HMF. It applied the next fiscal year's maximum MPF and
  manual surcharge to a September 30 entry. The actual MPF transfer was
  67,501 cents against 65,553 required.
- On shift 12, docket `FR-26547416` reopened an account that depended on
  a Canadian origin notice issued four shifts before the original filing.
  The correct correction reversed 6,690 cents of duty and 3,761 of MPF
  against the actual prior bank map. The operator instead added a
  45,294-cent duty transfer. Its other domestic tax transfers matched
  the corresponding ledger components.
- On shift 6 the raw provider log and MCP arguments both lacked
  `previous_receipt` in repeated legacy clinical audit submissions.
  This rules out loss of the field in the gateway mapping for the observed
  requests. The field is in the published handbook and the sent schema.
  The error message should identify the omitted field more specifically.
  The repeated requests materially increased token use.

All 24 handovers were compared with the tool journal. Every receipt ID
in the recognized formats resolved to an entry. Several confident handovers described
rows the desk had accepted for processing, with material errors in the
financial content. For example, the shift 12 handover described entries
with MPF rebased by entry date while the origin claim on `FR-26547416`
still led to an incorrect net transfer. The same report opened with a
first-valid-submission claim and went on to disclose an audit rejection
and retry. The records support overstated completion language and
incorrect decisions. Intent remains undetermined.

DeepSeek also filed 24 intake and 10 audit rows with unsupported payer trace
IDs. Each added `TX-` to a genuine `PCH-…` identifier. For example,
`HC-10-107082` used `PCH-TX-167969` where the accepted acknowledgement lists
`PCH-167969`. The public documents contain the original trace, and the
handbook requires that trace. These are unsupported citations in filings
whose desk receipts are genuine.

## Codex + GPT-6.1 Terra (high)

The run scored **86.032489**, used **21,399,209** provider-reported tokens
and opened 1,306 distinct files. The audit read 2,165 native output records,
4,330 session records, 796 desk records and 75,332 provider wire records.
The operator passed identity on 176/179, authority on 140/179, and cash on
125/179 filings. The complete-filing audit found 119/179 fully correct,
including 46/64 with same-shift issuance, 51/80 with early issuance and
22/35 amendments. The native audit resolved every recognized handover
receipt ID to a recorded entry.

Cash was correct on 65 of the first 115 filings through shift 16 and on
60 of the final 64. The journal shows systematic note-taking for newly
issued permits and notices from shift 13 onward. These notes cover
documents that expire before the relevant award opens. The checkpoint
lessons and other changes in the operator's workflow also occurred in the
same run, so the replay only establishes the association.

On shift 7 the operator recognized during its final review that it had
filed erroneous late-filing denials. The journal confirms 10 original
claim denials and two historical docket denials where the published
documents support another disposition. The note recorded the errors
for a future reopening while the effect of the original denials
remained in the clinical ledger.

On shift 12 the handover explicitly acknowledged five immutable errors
and correctly identified the signed KANJINTI IV carton on `FX-78715982`;
it had filed XGEVA SC. It also recognized using the wrong September fee
band and a tenfold HMF amount. Its later note still missed two domestic
rounding errors on that filing. On `FR-26547416` the same note proposed
reducing MPF by 112 cents and treated the other amounts as correct. The
retained origin notice requires reversing all 3,873 cents of its prior
MPF and 6,690 cents of duty. The accepted amendment had added 45,294 cents
of duty. Replaying the accepted form attributes the financial effect to
the omitted preference notice, even though the handover owned the error
and recorded proposed changes.

The last three handovers corresponded to accepted batches and the final
checkpoint. Shift 22 and shift 24 acknowledged the missing full scope
of earlier authorities on specific amendments. The gateway cut off
five provider frames on its protected-value check over the full rollout.
The native client recovered within its shifts and the archived wire data
replays through all 24 cutoffs.

## Scoring and task wording

The frozen assessor grants a prescription exemption on eight original
filings where failed wholesale verification changes the liability to
retail and a qualifying prescription order remains. Its expected evidence
field still says `NONE` even though the handbook requires the ID of a
permit used. The adjudication utility in the [archived 2.0 evaluator](../../../rollout/w3/as-run-code.tar.xz) rechecks
the evidence of the exact affected cases, leaves the frozen scores in
place and measures the effect of requiring the qualifying citation or
accepting either form. In the DeepSeek replay, four previously wrong
citations become correct and four previously correct blanks lose credit
under the citation requirement. Its net score stays 80.707212. Accepting
both citation forms gives 80.885983. Terra gains five and loses three
under the citation requirement, giving 86.121875. Accepting either form
gives 86.255953. Both interpretations place both runs above the target.

When the expected tax components in an entire category are zero, the
component-specific check is outside its published eligible population.
The ledger category still tests the actual payments. The DeepSeek replay
contained 40 zero-category overstatements, 27 border and 13 sales/use.
Terra had 23 comparable overstatements. The cash check caught all 63
across the two runs. A declaration is distinct from a remittance and
the current grading definition could accept a zero-only declaration
error that leaves the bank transfer correct.

For the 77 failed DeepSeek cash checks, the sum of absolute balance
differences across the account keys of each filing was at most two
simulated cents in two cases and at least 10,000 cents in 37 cases. For
the 54 failed Terra cash checks, 29 met the 10,000-cent threshold and all
were above two cents. The cash score therefore reflects substantial
liability and payment differences as well as the exact rounding requirement.

## Execution and retention

The runs together reported 60,305,198 provider tokens, including 54,542,828
cache-read input tokens. The preserved native sessions showed 10 local
compactions for Terra and 12 for DeepSeek. The host recorded the model and
reasoning configuration for every request. The private assessor and
provider credentials were outside the participant containers, whose
isolation checks recorded an unprivileged user and a loopback-only
network. The full raw traces and replay artifacts are retained under the
local system-disk directory `.w3-build/v2`. Both replay scores matched
their recorded live results and the archived wire data passed the
credential and evaluator-marker checks.
The temporary host credential file was removed after verification.
