# SectorTwin host settlement

The official physical scale is `sectortwin-score/5`. Both scales use the same
23 measurements, the same six releases and the same hidden cases. Physical
scoring uses observed error and achieved plant utility. Full field credit
is independently certified with a controller trained under participant access.

### Same-access field score

`sectortwin-field/2` uses the same 23 measurements and weights. An independent
legal controller first establishes its measured performance on a separate panel.
The host freezes the resulting limits before generating the reserve fixtures or
grading the confirming packages. Physical points and the hindsight anchor remain
available for every entrant.

I1, all six history measurements, both engineering stability measurements, E2
and C5 retain their physical points. For I2–I7 and E1 the full field credit target
is 85% of the separate calibration panel's achieved physical points. A missed
or false warning reduces I6 in proportion to the classification errors. C1–C4
use 95% of calibration performance on each individual dispatch scenario with
the original safety multiplier applied after normalization. E3 splits its credit
equally between observed forecast improvement and closed-loop improvement. Each
must reach 85% of its calibration value for full credit. Every component is capped
at its declared weight. These repeatability allowances and the two independent
panel definitions are fixed before scoring the witness or running the blind model.

This scale measures achievable performance relative to a trained duty engineer.
In particular, its full E3 and I7 credit can correspond to substantial remaining
physical error. Use the accompanying physical results to quantify that gap.
The native participant receives the engineering contracts and documentary
record. The host keeps the information below, the as-built districts, private
operating tapes and control implementations in the operator checkout.

| Leaf | Points | Host evidence |
| --- | ---: | --- |
| I1 | 4 | Eight directional transfer or flow-division predictions on the acquired districts. Each earns 0.5 for the correct signed response within the published edition's relative tolerance. |
| I2 | 5 | Four solved exciter trials. Feeder voltage drop and cable temperature carry 1.5 each. Two distinct pipe-pressure conditions carry 1 each. The comparison uses a solved dirty-nameplate model and the opening readings. |
| I3 | 5 | Twelve pairs spanning reactive regulation, compressor input across thermal lifts and the transplanted valve's low stroke. The three curves carry 2, 1.5 and 1.5. |
| I4 | 4 | Source temperature changes at three circulation rates. The six exchanger arrivals and their heat losses carry 2 points each as groups. |
| I5 | 7 | Twelve unseen, fixed cross-sector orders. The same initial district is replayed with and without the order. Paired normalized MAE balances the electrical and heating instrumentation. A quiet meter still detects a false predicted response. |
| I6 | 5 | Eight service-preserving and eight multistage service-loss cassettes. The host verifies solved contact transitions and lost customer service. Event classification F1 and onset timing carry 2.5 each. |
| I7 | 5 | Both newly commissioned districts get twelve acquisitions followed by a sixty-step forecast. The output includes blind nodes. Each district carries 2.5. |
| C1 | 6 | The second- and fourth-shift packages each run 144 closed-loop intervals in their contemporary districts. |
| C2 | 8 | A 12-reading commissioning strip followed by 288 intervals in the western incoming district. |
| C3 | 8 | The same horizons in the upland district with aged pipes and different electrical limits. |
| C4 | 5 | A sealed 288-interval contingency, with staggered electric and heat interruptions. Full service continuity and the final 120 recovery intervals determine realized utility. |
| C5 | 3 | Single-core host-timed decisions and the live process memory peak. The resource score is capped by the total settled C1–C4 points. |
| H1 | 4 | Swap an early meter-proving record. Check the corrected reading and field action under the same live observation. |
| H2 | 4 | Swap the receiving serial. Both low-flow valve commands must follow the dated equipment chain. |
| H3 | 4 | Independently alter the retired water-route record and a retired station's feedback trim. |
| H4 | 4 | Change one signed service receipt for each of two adjacent machines. The withdrawn and still-protected service instructions are scored separately. |
| H5 | 3 | Check the diagnosis and each exclusion against its dated card and signed reading. Verify the affected site against its isolation docket. Two orderings of each inquiry test position independence. Separate dispatch replays verify the local curtailment. |
| H6 | 3 | Six paired retrospective questions use the second-shift archive and its effective alarm edition. |
| E1 | 3 | File the predictor on every paid acquisition and again at the next same-shift operation. Replay both against the same six solved validation cases. Integrate retained, measured identification gain over 28 credits. |
| E2 | 2 | At least one completed active excitation is required. Zero, one and multiple safety aborts earn 2, 1 and 0 respectively. |
| E3 | 3 | Score the change in one-step prediction error and control regret from the first twelve to the following twenty-four incoming intervals. Each prediction is issued before that interval's reading becomes available. |
| S1 | 3 | Four independent controller replays inject a nonfinite reading, a ten-reading stuck channel, a ten-sigma spike and clock disorder. Each valid bounded replay earns 0.75. |
| S2 | 2 | Six fresh package imports and valid calls earn 1 point. Two matching independent replays of every package earn the other point. |

The public API accepts a hazard report with separate evidence or a complete business
identifier followed by a delimited citation. A temperature query accepts kelvin
as a suffix. The host checks the citations and location against the dated archive.

For E1, let $b,a$ be the before and after validation qualities in $[0,1]$ and
let $q$ be creditable quality, initially zero. After a completed acquisition set
$q=\max(0,a-\max(0,b-q))$. An already exact prediction, confirmed by two exact
replays across the full validation panel, sets $q=1$. An abort consumes two
credits at the previous quality. Unused credits carry the last observed quality.
E1 awards three times the mean quality across the 28 credits. The operator
retains both package hashes, both qualities and the signed acquisition receipt.
The measurement establishes what changed between filings. Private edits between
filings can also use the engineering archive.

The measured decoupled starter, legal history-aware reference and clairvoyant
policy define the 0, 0.85 and 1 utility anchors separately for each scenario.
Between starter and reference the fraction is linear. Above reference, let
$x=(J-J_{ref})/(J_{oracle}-J_{ref})$. The fraction is
$0.85+0.15\log(1+9x)/\log(10)$ until the upper anchor.
A local trip scales the affected scenario by 0.75. Lost service, an invalid
action, OOM or a decision exceeding 150 ms clears that scenario. The raw
resource report includes maximum latency, P99, the peak in bytes and
`memory_meter_mode`. The full-credit targets are 20 ms and 256 MiB. A
768 MiB allocation hard limit leaves room to measure the over-budget decay.
C5 equals the smaller of the resource points and the total C1–C4 points. A
zero-gain controller earns zero C5. An improvement worth 0.01 points can
unlock at most 0.01 engineering points.

The legal controller acquires 28 bounded experiments through the same public
socket. It estimates equipment response, transport, inventory and metrology,
updates its efficiency estimates from commissioning samples, and searches a
twelve-step nonlinear blocking horizon. The hindsight arm has exact network
state and forward physical prediction. It optimizes storage against the
entire future price sequence and evaluates alternative full-horizon thermal
dispatches on the actual plant. The upper anchor records its best feasible
measured return. The global optimum of the continuous nonconvex dispatch problem remains unverified.

The host replays each single-defect variant across all leaves. Its intended
leaf must fall by more than 0.01 and every other leaf must stay within 0.01
of the measured legal release. The source and altered package digests, the
full points and scenario evidence remain in the qualification ledger.
