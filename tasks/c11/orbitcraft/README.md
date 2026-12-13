# C11 · OrbitCraft 2.2

An engineer maintains a civilian Earth-observation planner through five consecutive English work orders. A repair can restore some batteries from the same launch while leaving others impaired. A downlink with spare capacity can be outside the customer's permitted jurisdiction. These decisions affect which images reach a paying customer. The operator must carry the applicable register and a buildable planner through each handover.

| Attendance | Work order | Active hardware | Profiling allowance |
|---|---|---|---|
| 1 | Polar floodplain demand, launch-batch recalls and impaired wheels | 180 vehicles, 36 sites | 4 |
| 2 | Overseas custody, laser relays, six commissioned commercial sites and the final battery packet | 200 vehicles, 42 sites | 4 |
| 3 | Stereo acquisitions and 42 thermal handbacks with different legal status | 220 vehicles, 42 sites | 4. Suite A retires at handover. |
| 4 | Preserve executed work, revise the forecast and insert 240 emergency requests | 240 vehicles, 42 sites | 4. Suite B retires at handover. |
| 5 | Deliver the adaptive planner across mixed and extreme demand and answer dated questions | 240 vehicles available, 42 sites | 2 |

**The participant works in an offline Docker checkout.** Six public commands expose status, static fleet search, local validation, performance profiling, profile comparison and release sealing. A planner may use C++20 or Rust. The one-core, 1 GiB budget applies to each planner execution. Ordinary cases allow 8 s and incident repairs allow 800 ms. The model session has no benchmark request cap. Earlier releases, notes, public reports and operating records persist through all five attendances.

## Worksite and evidence

The public projection contains 686 opening files and successive deliveries of 96, 104, 106 and 94 files. Its 676 operating records each contribute one real qualification reservation. The applicable interval requires a signed release from one file and a tracking-clock reduction from another. The launch catalogue, installed payloads, telemetry component identifiers and duty names have separate registrars. Hardware commissions enter the operating archive in dated tranches.

The opening engineering checkout contains 64 files, including the wire interface, C++ and Rust support, local analysis tools and 37 executable conformance programs. Those programs exercise 185 ordinary, amended and boundary scenarios. The source inventory counts generated executable case specifications separately from hand-authored utility code. The opening data add 128 practice missions and 126 geometry files. The four subsequent deliveries contain 92 further practice missions in total. The fourth delivery has 24 weather drills with feasible predecessor plans and commitments. The fifth has 16 ordinary planning missions and six repair drills.

The four fictional shells contain 84 optical, 72 radar, 48 agile and 36 relay vehicles across 24 planes. The author propagates the constructed constellation in Orekit using EOS-Bench eccentricity and phase inputs, ITRF coordinates, WGS84 surface points and solar ephemerides. Real geographic coordinates locate the 42 simulated sites. The upstream revision and data hashes are pinned. [EOS-Bench source](https://github.com/Ethan19YQ/EOS-Bench/tree/af994ce4d50f393405289b4f51518e8d388d310a)

## Private evaluation

| Component | Maximum | Evidence |
|---|---:|---|
| Final operations | 36 | 30 mixed cases, 20 cases with 8,000 requests and at least 140,000 arcs, and 24 distinct weather incidents. The lowest five static-case scores and feasible stereo / expedited home-relay conversions count separately. |
| Frozen milestones | 14 | Four sets of 20 missions executed by the release submitted at the corresponding handover. |
| Historical operating decisions | 26 | 104 paired field orders and 5 previously unseen questions computed from the frozen second-attendance data. Every pair has an unchanged archived disposition and a signed counterfactual. |
| Learning and adaptation | 14 | Changes after actual profile feedback, forced-strategy ablations, retired-suite retention and timed incumbents. |
| Feasibility and engineering | 10 | Eight operational constraint families, Linux time and memory receipts, five clean offline builds and repeated schedule identity. |

**The 100 points are recorded as 28 independent rows under 24 parent IDs.** A physical violation zeros the affected case's optimisation score. For a field-order pair, a constant dispatch earns zero historical credit. A responding dispatch can receive credit on a side where the delivery is actually legal. The judge checks focal acquisitions and ground manifests, so moving unrelated operations or changing whitespace cannot establish responsiveness.

Each optimisation case has an integer-replayed LP dual bound and independently verified feasible witnesses. The utility curve assigns 0% at zero utility, 25% at the lawful greedy anchor and 85% at the bounded reference. Interpolation between these anchors is linear. This credits useful partial dispatch while reserving 75% of the optimisation credit for work beyond greedy. Better plans earn a concave bonus up to the certified bound. The evolution measures use actual legally delivered utility divided by the instance bound. This preserves profile improvement, retention and anytime performance below the optimisation anchor. The alternative routes are run with the same release and features. The routing gain measures how much of the measured advantage over the best fixed branch the adaptive planner recovers. Published diagnostic reports contain development performance. The final corpus, bound certificates, scoring weights, rubric and answer files stay outside the participant's mounts.

### What the score establishes

Report final service (O), milestone deliveries (M), paired operating changes (H1–H7), dated answers (H8), adaptation (E) and engineering (V) separately. When a solver fails to deliver on either side of a pair, its zero operational credit provides limited evidence about its knowledge of the underlying rule. Edition 2.2 requires full stereo geometry before recognising an intended stereo delivery and two legal, on-time, nonempty identical plans for reproducibility credit. A clean build earns its own credit. Decimal zero padding and ordinary whitespace are accepted across scoring and diagnostics.

Both harnesses receive the same buildable starter and public direct-delivery smoke test. To compare runs under a time budget, pass the same `--attendance-seconds N` to both launchers before starting the first attendance. Omit the option in both for uncapped model working time. Record model, reasoning settings, harness and provider disruptions alongside the scores. The two archived campaigns had different execution conditions. [Final scores and original trajectories](../../../rollout/c11/orbitcraft/)

## Reproduce

Run the commands from the repository root with Python 3.11 or later, a C++20 host compiler, Docker and the Python packages in `tasks/c11/orbitcraft/author/requirements.txt`. Choose a Docker engine that permits CPU-clock sampling through Linux perf. The archive builder uses the supplied contact atlas. The optional geometry and contact builders reproduce it from the pinned upstream source. The frozen operations bundle supplies exact certified bounds, scored anchors and feasible plans for all 283 cases. Calibration reconstructs the large mission files and checks their original hashes. This keeps each scoring curve fixed across author machines. The full author directory is an evaluator checkout.

```sh
docker build --target seat -t orbitcraft-seat:2 tasks/c11/orbitcraft
docker build --target referee -t orbitcraft-referee:2 tasks/c11/orbitcraft
python -m tasks.c11.orbitcraft.author.prepare prepare "$ORBIT_WORK"
python -m tasks.c11.orbitcraft.author.prepare calibrate "$ORBIT_WORK"
python -m tasks.c11.orbitcraft.author.prepare controls "$ORBIT_WORK"
python -m tasks.c11.orbitcraft.author.prepare admit "$ORBIT_WORK"
```

Set `ORBIT_WORK` to a dedicated local author directory. On Linux arm64, `python -m tasks.c11.orbitcraft.author.offline_image "$DEB_CACHE"` builds from the content-locked Debian package set used for calibration. The builder fetches verified packages before the two offline image builds. Source snapshots and all resource measurements remain local. The admission check binds the material, checker, scoring implementation, source hashes, case inventory and actual image IDs.

```sh
python -m tasks.c11.orbitcraft.run "$ORBIT_RUN" "$ORBIT_WORK/deck-locked" "$ORBIT_WORK/vault" \
  "$ORBIT_WORK/verify" "$ORBIT_WORK/acceptance/admission.json"
python -m tasks.c11.orbitcraft.audit "$ORBIT_RUN"
```

Set `ORBIT_RUN` to a new directory for each campaign. The formal configuration uses native Codex, GPT-6.1 Terra, medium reasoning and one continuous thread. The optional `--mode reset-with-notes` opens a new thread at each handover, preserving the same files, source history, tool permissions and note-taking opportunity. Each condition writes a distinct trajectory directory.

For new measurements of the sealed programs, run `python -m tasks.c11.orbitcraft.grade RUN VAULT CHECKER NEW_OUTPUT`. To use the original timed worker receipts, run `python -m tasks.c11.orbitcraft.rescore RUN VAULT CHECKER ORIGINAL_EVALUATION NEW_OUTPUT`. The latter reapplies the physical checker to saved plan bytes, verifies sealed identities and repeats clean builds. It reruns the five short historical queries on older archives that lack their complete worker receipts. The raw model transport, tool exchanges, public reports, frozen sources, binary receipts and private item-level judgments have separate paths. Regrading does not call a model.

### Native Claude Code / DeepSeek Flash

Use `python -m tasks.c11.orbitcraft.claude AUTHOR_ROOT NEW_RUN` with the provider credential in the host environment (`ARK_API_KEY`). Alternatively append `--provider-command` and a host-side Chat Completions transport reading JSON from stdin. The client receives a temporary loopback credential and only the isolated desk shell. The signed case corpus, optimisation anchors and hidden evaluation stay on the host. This configuration uses direct-response mode and a continuous five-attendance Claude Code session.

For an evaluation with a per-attendance wall-clock budget, set `--attendance-seconds N` before the provider transport options. This optional run setting controls model working time. The shell passes the remaining time to each command. On expiry the host records the cutoff, settles in-flight desk operations, freezes the checkout and resumes the same native session for the next order. Large terminal results have a full copy under the participant’s /tmp directory and a short preview on the wire. A clean build can fail at handover. The receipt preserves that outcome and any missing final reply.

To use a configured OpenAI-compatible endpoint, provide `--upstream-url` and `--model` together and set `C11_API_KEY` in the host environment. Pass the complete Chat Completions URL and the exact model ID. The profile uses a 272000-token compaction window at 90% and an 8192-token output cap. Known DeepSeek and Qwen model IDs use direct-response settings. Other models use the provider's default thinking behavior. Pass the same `--model` to `claude_audit` to check the manifest and both sides of the API exchange. Place these options before `--provider-command` when the command supplies its own transport credentials.
