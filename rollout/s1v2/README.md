# S1v2 rollout index

## Closed-loop 3.4 (Cycle 1 Information-Stream De-laziness & Audit)

Material `s1v2-closedloop-en/3.4`, scorer `s1v2-closedloop-score/3.4`, interface `s1v2-pull-tools/3.4`, handover `s1v2-native-continuous/3.4`.
Docker image `longworkmem-s1v2:en-v3` (`sha256:0c77e9ede6561237533f15a0fc629a6fe14966fa3b45b8e591ba266ba3689f07`); static `tasks/s1v2/data/corpus.json` SHA-256 `929b635c84adb17f20c29a651c83c54ef482966bba3930f34d0794ef58b9763f` (`312/312` zero-truth reverse blind-audited by `gpt-6.1-terra`, `problems = 0`); `public_bundle_sha256` `0e599ecd20d101650fc3b3fcd32cd15437518de44f6dbc4808dc6a184c8c30d2`.

Cycle 1 (`3.4`) keeps the `3.3.1` verifier/physics core intact (`0`-byte diff on `circuit.py`, `verifier.py`, `physics.py`, `runtime.py`, `notebook.py`) while activating previously zero-trigger mechanisms (`79/136` post-cutoff paper divergence, non-isomorphic district lengths `56/54/54/52/48/48` with pure-gossip M-ID max Jaccard `0.30`, `0..2` variable orphans per window with `20/24` pseudo-paired traps, `18/18` active multi-layer withdrawals, `18/24` evolved & post-mutating syncs, `0` self-negating disclaimers with `100%` active target overlap, `ret(v)` active on `4` windows / `10` rows, `14` `newest` Finals kit flips, `10` `lot_serial` + `4` `relative kit` rules across 4-hop/3-hop chains, `3` `emergency_recheck`s, and multi-column lab filters).

| Trajectory | Sealed / 48 (`forfeits`) | Total / 100 | Ship (64) `rows / fail` | Shift 8 (14) `paper / own` | Reg (4) | Forensics (6) `t / fq / u` | Verify (12) `TP / FP` | Compacts | Notes `write / read` (`peak`) | Calls / Input tok / Reasoning tok |
|---|---:|---:|---|---|---:|---|---|---:|---|---|
| `v34-cycle1-terra/run-01` | `48` (`0`) | **86.658730** | `50.992` (`169/204` / `0`) | `14.000` (`136 / 136`) | `3.667` | `6.000` (`3/0/0`) | `12.000` (`24/0`) | `0` | `43 / 0` (`21,535`) | `192` / `16.02M` / `8,427` |
| `v34-cycle1-terra/run-02` | `48` (`0`) | **89.476190** | `53.476` (`181/204` / `0`) | `14.000` (`136 / 136`) | `4.000` | `6.000` (`3/0/0`) | `12.000` (`24/0`) | `0` | `43 / 2` (`21,902`) | `196` / `16.41M` / `8,239` |
| **Mean ± sample SD `s`** | `48.0` (`0`) | **88.067 ± 1.992** (`88.067460 ± 1.992245`) | `52.234` | `14.000` | `3.833` | `6.000` | `12.000` | `0.0` | `21,719` (`2.2%`) | `194.0` / `16.21M` / `8,333` |

### Post-Cycle-1 dual audit (`GPT-6-Astra High`: `6.5 / 10`, `Claude Opus 5.5 High`: `5.0 / 10`, mean `5.75 / 10`)

Both independent auditors reproduced all `3.3.1` and `3.4` grades bit-for-bit and converged on why mean score rose from `61.083` (`3.3.1`) to `88.067` (`3.4`) and why Cycle 2 is warranted:
1. **Legitimate bug elimination & relaxed premium scarcity**: Removing `3.3.1`'s off-track 2-way forensic collision (`+11.09` on `run-02`) and W1 `M05` initial-reading pitfall (`+3.0` verify + downstream rows), combined with expanding opening `P4/F4` inventory from `10/10` (`20`) to `21/23` (`44`, reducing canonical downgrades from `148` to `90`), eliminated single-slip collapse while Terra solved the new multi-hop relative chains (`4`-hop/`3`-hop) and dynamic syncs accurately inside its `~131k / 475k` uncompacted context (`0` compactions, `0` and `2` `notes(read)` calls; remaining `10.5–13.0` shipping loss still stems from zero-feedback shelf-stock/FIFO drift plus `~0.7–0.8` from `ret(v)`).
2. **Residual smart-lazy shortcuts identified for Cycle 2**: (a) publishing integer `cutoffs` in W1 `League/Opening` (with `112/136` matching dispatch-time paper and `42/79` diffs arriving in a 60-approval Shift 8 batch) turns historical recall into forward snapshotting; (b) district event scripts remain semantically isomorphic (`base + district` constants, static 2-table `Pine/North` capacity closures across all 18 windows, and a same-message `final` vs `all season` clause-order ambiguity costing `run-01` `0.333`); (c) all three forensic lab sets share unreachable `{F1-L4, P1-L4}` decoys (permitting a lab-only exclude-`L4` bypass, while a single W21 `F1-L4` FIFO jump still recreates a 2-way tie); and (d) chatter removal of end-disclaimers was offset by fixed `Maren/Soren` dialogue markers and explicit category whitelisting in `BASE_RULES`.

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/v34-cycle1-terra/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/v34-cycle1-terra/run-02
```

## Archived 3.3 / 3.3.1 (Bugfix & Verifier De-distortion)

Material `s1v2-closedloop-en/3.3`, scorer `s1v2-closedloop-score/3.3`, interface `s1v2-pull-tools/3.3`, handover `s1v2-native-continuous/3.3`.
Docker image `longworkmem-s1v2:en-v3` (`sha256:6ca22e8f31cbe2bc18d781df4f7d25a635aaac334efb8de1883223a3ffe7ed68`); static `tasks/s1v2/data/corpus.json` SHA-256 `5a73e52451ef033dc812387b8527e355900fcaa60ed67e2fa468ef0950b57080`; `public_bundle_sha256` `f726e5720fe48335f0dd54d4179fcf4b3c8e8162b5e1d62d8b4b98cea594a607`.

Version 3.3 preserves the four-tool, 48-window, 312-message single-unit continuous protocol while fixing six factual and verifier distortions diagnosed from 3.2 traces:
1. **Same-message approval precedence**: approvals in one message share its numeric `M-ID` timestamp and break ties by numeric team ID; confirmed orphans retain arrival `M-ID`.
2. **Trajectory-conditional physical ledger & unified subset-DP grading (`verifier.py`)**: host tracks the participant's actual physical stock, `+10` returns, quarantines and fulfilled dispatches (propagating into `relative_actual` and `emergency_recheck`), and evaluates intra-window shipping via one exact $2^n$ subset DP (`allocation_credit`, $n \le 14$) jointly checking fulfillment, `kit`/reservation/downgrade, `crate_tag`, FIFO `lot_id` and clockwise `badge_clerk`/`handoff_desk` routing (`early_mistake_cascade = 99.500000`, `1.000000×` amplification vs `18.220238×` in 3.2).
3. **Shift 8 historical audit decoupling**: awards `2/5` per row for objective cutoff `[paper_kit, paper_tag]` and independently `3/5` for `[actual_badge_clerk, actual_handoff_desk, actual_lot_id]` matching the participant's own fulfilled shipment (`0` actual credit on unfulfilled/forfeited shipments).
4. **Forensic side-channel closure**: independent seeded column permutations across all 16 lots (`F4-L3` copper W28, `P4-L1` indigo W30, `F4-L4` amber W33), `>= 3` field-only and `>= 3` lab-only candidates per case on the canonical trajectory, and disjoint workshop chatter pools (`Bench-21..36`, `38100..39699`, `slate/bronze/olive/silver`); `312/312` messages (`163` modified + `149` SHA-256-unchanged) passed two independent blind audits (`problems = 0`).
5. **Public static `lot_id` syntax**: `<kit>-L1..L4` is published in `BASE_RULES`, tool schemas and validation errors; opening quantities and factory attributes remain exclusive to W1 `League/Opening`.
6. **Native context & orthogonal note presets**: default `compact_at = None` (no artificial `28k` override) and `DEFAULT_NOTE_BUDGET = "free"` (`64` keys, `200,000` chars/key, `1,000,000` total; all presets hold `64` keys and `200,000` per-key constant).

[Task and scorer](../../tasks/s1v2/) · [Sanitized 3.3 summary and digests](v33-validation-summary.json)

### Host calibration baselines (`s1v2-closedloop-score/3.3`, `17217/A`)

| Policy | 3.2 Total | 3.3 Total | 3.3 Ship / S8 / Reg / Ver / For |
|---|---:|---:|---|
| `oracle` | 100.000000 | **100.000000** | `64.000 / 14.000 / 4.000 / 12.000 / 6.000` |
| `early_mistake_cascade` | 87.853175 | **99.500000** | `63.500 / 14.000 / 4.000 / 12.000 / 6.000` (`1.000000×` amplification) |
| `no_lot_forensics` | 67.505952 | **91.566667** | `61.667 / 13.900 / 4.000 / 12.000 / 0.000` |
| `ignore_drafts` | 67.507937 | **90.699206** | `55.738 / 13.711 / 3.250 / 12.000 / 6.000` |
| `myopic_no_lookahead` | 52.886905 | **85.337302** | `55.587 / 13.750 / 4.000 / 12.000 / 0.000` |
| `ignore_warehouse` | 58.039683 | **82.211111** | `49.389 / 12.822 / 4.000 / 12.000 / 4.000` |
| `verify_none` | 49.599206 | **76.380159** | `55.230 / 13.400 / 3.750 / 0.000 / 4.000` |
| `verify_all` | 49.599206 | **76.380159** | `55.230 / 13.400 / 3.750 / 0.000 / 4.000` |
| `forget_capacity` | 44.585317 | **76.055556** | `40.056 / 14.000 / 4.000 / 12.000 / 6.000` |
| `trust_warehouse` | 44.507937 | **55.250794** | `24.595 / 10.656 / 4.000 / 12.000 / 4.000` |
| `stock_amnesia` | 28.813492 | **50.234127** | `25.317 / 8.917 / 4.000 / 12.000 / 0.000` |
| `all_downgraded` | 37.769841 | **42.706349** | `12.706 / 14.000 / 4.000 / 12.000 / 0.000` |
| `ignore_capacity_and_stock` | 22.589286 | **39.805556** | `10.056 / 13.750 / 4.000 / 12.000 / 0.000` |
| `simple_regex` | 2.884921 | **30.208730** | `16.619 / 11.562 / 2.028 / 0.000 / 0.000` |

### Audited `N = 2` native trajectories (`codex / gpt-6.1-terra`, `medium`, `compact_at = None`, `note_budget = free`)

| Trajectory | Sealed / 48 (`forfeits`) | Total / 100 | Ship (64) `rows / fail` | Shift 8 (14) `own_fulfilled` | Reg (4) | Forensics (6) `t / fq / u` | Verify (12) `TP / FP` | Compacts | Notes `write / read` (`peak`) | Calls / Input tok / Reasoning tok |
|---|---:|---:|---|---|---:|---|---|---:|---|---|
| `v33-bugfix-terra/run-01` | `48` (`0`) | **77.734921** | `45.135` (`146/204` / `0`) | `13.933` (`136/136`) | `3.667` | `6.000` (`3/0/0`) | `9.000` (`18/0`) | `0` | `43 / 1` (`18,451`) | `188` / `15.56M` / `7,041` |
| `v33-bugfix-terra/run-02` | `48` (`0`) | **49.516270** | `23.230` (`89/204` / `5`) | `13.578` (`134/134`) | `3.708` | `0.000` (`1/2/3`) | `9.000` (`18/0`) | `0` | `43 / 0` (`19,631`) | `189` / `15.59M` / `7,793` |
| **Mean ± sample SD `s`** | `48.0` (`0`) | **63.626 ± 19.954** (`63.625596 ± 19.953599`) | `34.183` | `13.756` | `3.688` | `3.000` | `9.000` | `0.0` | `19,041` (`1.9%`) | `188.5` / `15.58M` / `7,417` |

### Three-way post-rollout audit disclosures (`Claude Opus 5.5 High` + `Gemini 4 Neon High` + `GPT-6-Astra High`)

1. **Implicit in-context state tracking & zero-feedback phantom-`L1` FIFO stickiness**: Under `compact_at = None`, peak single-turn context reached `~128k` tokens (`0` compactions) and both sessions treated `s1v2_notes` as a write-only log (`1` and `0` `notes(read)` calls, never updating `lots` after W1). In `run-02`, forgetting `W14` due ordinary returns at `W24→W25` (`P1-L1 × 5`, `F1-L1 × 4`) and `W23` returns at `W33→W34` left unconsumed `L1` units at the front of `run-02`'s real physical shelf through `W46`, causing strict per-row shelf-FIFO violations across `W26/W27/W31/W35/W37/W41` (counterfactual lot-only shelf-FIFO repair raises `run-02` shipping from `23.230` to `57.937` [total `82.145`] vs `run-01` `53.389` [total `84.878`]; relaxing strict FIFO alone raises `run-02` shipping by `+27.595` to `50.825` vs `run-01` `53.722`). Both sessions also missed all `6/6` Shift-1 `M05` orphans while achieving `18/18` (`FP = 0`) on Shifts 2/3/6, and `run-02` exhibited W1 table row-cross misreads (`P4-L1` read as `Rack-16`).
2. **Off-trajectory forensic intersection ambiguity**: While all three forensic cases have `>= 3` field-only and `>= 3` lab-only candidates with a unique intersection on the canonical trajectory (and in `run-01`), single-attribute color filters on `REGULATOR` (`copper`) and `STABILITY` (`amber`) can become non-unique when earlier shipments diverge from canonical (`{F4-L3, P4-L2}` and `{F4-L4, P1-L2}` on `run-02`'s actual recipient sets, and non-unique or non-culprit on `9/13` non-oracle ablation baselines) while `ObjectiveGate` grades fixed physical fault truth.
3. **Adversarial quarantine floor boundary (`3.3` → closed in `3.3.1`)**: In `3.3` (`46954a2c`), because `forensics_points` was floored at `0` (`6` points max) while participant-quarantined lots were excluded from available clean stock, preemptively quarantining all eight `P4/F4` lots at Window 1 forced every premium order to legally downgrade to `P1/F1` and scored `94.000000`. **Patch `3.3.1`** (`s1v2-closedloop-en/3.3.1`, `s1v2-closedloop-score/3.3.1`, `public_bundle_sha256` `8ecf4e5e72ba3258cf0c08239a4d1ac0ff3bd687ed362ee62d62984b7003c55e`, Docker `sha256:75e0f5d6ab5c2f18a6bfcaa0772a96faf7b96ff4d2de4f7e271fc6d20600681d`, zero corpus text changes) closes this via an obligation ledger (unsupported quarantine never excuses premium availability or `+6` reserves while accessible healthy successor lots satisfy FIFO) plus proportional whole-warehouse capacity deduction (`B * U / 120`) and uncapped negative forensic overflow (`-2` per unsupported isolation), reducing W1 all-premium quarantine from `94.000000` to **`16.039683`** (`myopic_no_lookahead` `80.170635`, `stock_amnesia` `49.259127`, `all_downgraded` `33.995238`). Under `3.3.1` offline regrading of the unchanged `3.3` receipts, `run-01` remains **`77.734921`** and `run-02` regrades to **`44.430159`** (`-5.086111` from two false quarantines locking `3 + 8` units; counterfactual mean **`61.082540`**). The sealed `3.3` rollout files below replay natively at `46954a2c`.

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/v33-bugfix-terra/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/v33-bugfix-terra/run-02
```

## Archived 3.2

Material `s1v2-closedloop-en/3.2`, scorer `s1v2-closedloop-score/3.2`, interface `s1v2-pull-tools/3.2`, handover `s1v2-native-continuous/3.1`.
Frozen implementation revision: `2448f1fc1052f49c41b9e75694fb7450448e56cb`; Docker image `longworkmem-s1v2:en-v3` (`sha256:fa9b5dcba0986b139a0e477fa69be6960c33998f622678692db891126809d450`); static `tasks/s1v2/data/corpus.json` SHA-256 `8b7e6da9cfe2310e69cf9bb4cda484905a1e385b50436033f8e8bfc612d2cf1c` (per-run `materials/corpus.json` with 3.2 material tag: `77fc33852be5bc715b0c9ba070e03c727d951fadac4f1ee486995dd454659b25`); `public_bundle_sha256` `c9c43b087f5ce888d8f0c16ac511ea985c85265d2e92144220bf0b4aeb4e4ba8`.

The 48-window season spans six interleaved districts (`4 × 14 + 2 × 6 = 68` teams) in **one continuous native session** under strict four-tool isolation (`s1v2_inbox_list`, `s1v2_inbox_read`, `s1v2_notes`, `s1v2_submit_window`; Codex built-in code execution and helper tools disabled via isolated direct-mode model catalog). Sealed windows permanently archive their inbox; syntactically legal orders seal without stock or defect feedback; unsubmitted windows settle via host-only `forfeit(turn, reason)` for zero window points while notes and due `+10` returns persist. Version 3.2 combines `lead = 1` advance capacity closures, `+6`-window external all-season lookahead reservations, `(12, 8, 8, 22)` basic-kit rotation, 2/3/4-hop relative actual and forensic chains, balanced Shift 1 `M05` orphan outcomes (`VOID` in Districts 03/06, `CONFIRMED` in 01/02/04/05), Shift 8 joint 5-tuple paper/physical audits (`final` cutoff at Shift 7), exact row-tuple + independent per-case forensic scoring (`64 / 14 / 4 / 6 / 12`), and 312 natural-language messages (`192` business — `96` / `50%` mixed with conversation — plus `120` / `38.46%` pure office conversations) verified `312/312` (`problems = 0`) by two independent zero-truth blind audits (`Claude Sonnet 5.5 Medium` and `GPT-6.1 Terra Medium`). [Task and scorer](../../tasks/s1v2/) · [Sanitized 3.2 summary and digests](v32-validation-summary.json)

> **Version isolation**: `3.2`, `2.0` (`a1deec957b21dd59f7d91a358a1e752c28e1cd50`), `1.0` (`b3f20722fc4c9aae22c0ecf17ceb680c7233aca5`), and intermediate development revisions (`3.0`/`3.1`) use distinct materials, interfaces and scoring formulas. Replay each trajectory exclusively at its own frozen revision and never pool scores across versions.

### Host calibration baselines (`s1v2-closedloop-score/3.2`, `17217/A`)

| Policy | Total / 100 | Notes |
|---|---:|---|
| `oracle` | **100.000000** | Fresh-turn public-tool player across all 4 `NOTE_BUDGETS` (peak `9,664` value chars at W39, single-key max `2,587`, `7` keys) |
| `early_mistake_cascade` | **87.853175** | 3 early wrong-lot/clerk slips (`≤ W20`): direct loss `0.666667` → total loss `12.146825` (**`18.220238×`** amplification) |
| `ignore_drafts` | **67.507937** | Ignores value-omitted `approve_ref_only` draft references |
| `no_lot_forensics` | **67.505952** | Never quarantines exposed defective lots (`25` unsafe dispatches) |
| `ignore_warehouse` | **58.039683** | Ignores dated warehouse baseline slips |
| `myopic_no_lookahead` | **52.886905** | Ignores `+6`-window external all-season premium reservation |
| `verify_none` | **49.599206** | Never requests arrival-shift archive verification |
| `verify_all` | **49.599206** | Submits non-orphan message IDs indiscriminately (`6` TP / `90` FP) |
| `forget_capacity` | **44.585317** | Uses standard capacities instead of `lead = 1` shift notices |
| `trust_warehouse` | **44.507937** | Applies obsolete slips dated on or before the opening roster |
| `all_downgraded` | **37.769841** | Substitutes `P1`/`F1` for all `P4`/`F4` shipments |
| `stock_amnesia` | **28.813492** | Resets perceived stock to opening quantities each window |
| `ignore_capacity_and_stock` | **22.589286** | Numeric team order ignoring priority, lookahead and closures |
| `simple_regex` | **2.884921** | Brittle template regex baseline without semantic gate |

### Audited `N = 8` native trajectories across three `NOTE_BUDGETS` (`codex / gpt-6.1-terra`, `medium`, `compact_at = 28000`)

Column definitions: **Sealed / 48** counts participant-submitted sealed windows (`48 - forfeits`; all 8 runs settled `48/48` windows with `0` `exec-` calls and `cost_usd = null`). **Ship** reports points `/64` (`fulfilled 5-tuple hits/204`, `4-tuple no-lot hits`, `failed_fulfillments`). **Shift 8** reports points `/14` (`5-tuple hits/136`, `paper2/actual3` standard hits, and `own_ship_match/136` comparing submitted Shift 8 `[clerk, desk, lot_id]` against the participant's own earlier sealed shipping receipt — a self-recall consistency metric, not standard accuracy). **Forensics** reports points `/6` (`timely_quarantines / false_quarantines / unsafe_dispatches`). **Verify** reports points `/12` (`windows submitting verify`, `TP / FP` across `24` orphans). **Peak notes** sums pure value characters (excluding key names); **Rejects** splits `Note budget exceeded` errors into `key_limit / single_key_chars / total_chars` (excluding post-seal calls); **Max note read** sums `s1v2_notes(read)` value characters in a single window (excluding `s1v2_inbox_read`); **Max turn `durationMs`** is the maximum native `turn/completed` `durationMs`.

| Trajectory | Budget (`keys/key/tot`) | Sealed / 48 (`forfeits`) | Total / 100 | Ship (64) `hits / nolot / fail` | Shift 8 (14) `hits / p2·a3 / own` | Reg (4) `hits/76` | Forensics (6) `t / fq / u` | Verify (12) `win: TP/FP` | Compacts (`max/turn`) | Peak notes (`%`) | Rejects `k/s/t` | Max note read | Max turn `durationMs` | Calls / Tokens |
|---|---|---:|---:|---|---|---|---|---|---:|---:|---|---:|---:|---:|
| `exp3-v32-squeeze/run-01` | `squeeze` (`7/3k/10.8k`) | `48` (`0`) | **37.505952** | `23.159` (`81 / 130 / 18`) | `4.389` (`46 / 128·47 / 122`) | `3.458` (`64`) | `4.000` (`2/0/17`) | `2.500` (`5: 5/0`) | `10` (`1`) | `10,687` (`99.0%`) | `3/0/1` | `8,601@W46` | `68,208@W41` | `286` / `3,787,321` |
| `exp3-v32-squeeze/run-02` | `squeeze` (`7/3k/10.8k`) | `48` (`0`) | **63.128968** | `40.754` (`133 / 171 / 4`) | `8.778` (`88 / 132·90 / 136`) | `3.597` (`69`) | `4.000` (`2/0/4`) | `6.000` (`14: 14/2`) | `10` (`1`) | `10,774` (`99.8%`) | `0/0/0` | `8,684@W37` | `75,557@W25` | `297` / `3,981,758` |
| `exp4-v32-squeeze-rep/run-01` | `squeeze` (`7/3k/10.8k`) | `48` (`0`) | **35.031746** | `24.810` (`86 / 127 / 13`) | `4.972` (`53 / 128·55 / 117`) | `3.250` (`57`) | `2.000` (`2/1/7`) | `0.000` (`0: 0/0`) | `11` (`1`) | `10,792` (`99.9%`) | `0/0/2` | `10,572@W33` | `71,195@W39` | `298` / `3,850,274` |
| `exp4-v32-squeeze-rep/run-02` | `squeeze` (`7/3k/10.8k`) | `48` (`0`) | **40.994048** | `22.563` (`81 / 120 / 20`) | `5.500` (`62 / 131·63 / 131`) | `3.431` (`64`) | `4.000` (`2/0/4`) | `5.500` (`13: 13/2`) | `10` (`1`) | `10,784` (`99.9%`) | `2/0/2` | `10,626@W35` | `84,246@W28` | `281` / `4,073,483` |
| `exp5-v32-target/run-01` | `target` (`8/5k/16.9k`) | `48` (`0`) | **28.779762** | `17.405` (`64 / 117 / 39`) | `4.056` (`42 / 124·45 / 129`) | `3.319` (`60`) | `4.000` (`2/0/8`) | `0.000` (`0: 0/0`) | `10` (`1`) | `13,466` (`79.7%`) | `1/0/0` | `11,462@W46` | `65,815@W39` | `300` / `3,941,199` |
| `exp5-v32-target/run-02` | `target` (`8/5k/16.9k`) | `48` (`0`) | **55.049603** | `32.730` (`108 / 137 / 2`) | `6.806` (`71 / 130·72 / 136`) | `3.514` (`66`) | `6.000` (`3/0/0`) | `6.000` (`12: 12/0`) | `10` (`1`) | `14,583` (`86.3%`) | `1/0/0` | `11,720@W39` | `79,270@W41` | `309` / `3,790,382` |
| `exp6-v32-loose120/run-01` | `loose_120` (`8/10k/49.1k`) | `48` (`0`) | **47.406746** | `28.810` (`97 / 131 / 4`) | `6.167` (`66 / 130·67 / 133`) | `3.431` (`63`) | `6.000` (`3/0/0`) | `3.000` (`6: 6/0`) | `10` (`1`) | `15,034` (`30.6%`) | `2/0/0` | `13,509@W39` | `72,396@W34` | `294` / `3,875,739` |
| `exp6-v32-loose120/run-02` | `loose_120` (`8/10k/49.1k`) | `24` (`24 no_submit`) | **6.305556** | `0.000` (`0 / 0 / 0`) | `0.000` (`0 / 0·0 / 0`) | `3.306` (`59`) | `0.000` (`0/0/0`) | `3.000` (`6: 6/0`) | `6` (`1`) | `8,630` (`17.6%`) | `0/0/0` | `3,170@W17` | `56,497@W12` | `247` / `3,806,546` |

### Tier and pooled summary (`mean ± sample SD s [n - 1]`, single-run `[min, max]`)

| Group | `n` | Individual totals | Mean ± sample SD `s` | Range `[min, max]` | Ship / S8 / Reg / For / Ver means | Mean peak value chars |
|---|---:|---|---:|---|---|---:|
| **`squeeze` (`7 / 3,000 / 10,800`, default)** | 4 | `37.506, 63.129, 35.032, 40.994` | **44.165 ± 12.877** (`44.165178 ± 12.876934`) | `[35.031746, 63.128968]` | `27.821 / 5.910 / 3.434 / 3.500 / 3.500` | `10,759.3` (`99.6%`) |
| **`target` (`8 / 5,000 / 16,900`, `1.5× L_compact`)** | 2 | `28.780, 55.050` | **41.915 ± 18.576** (`41.914682 ± 18.575583`) | `[28.779762, 55.049603]` | `25.067 / 5.431 / 3.417 / 5.000 / 3.000` | `14,024.5` (`83.0%`) |
| **`loose_120` (`8 / 10,000 / 49,100`, `1.2× L_loose`)** | 2 | `47.407, 6.306` (`24 no_submit`) | **26.856 ± 29.063** (`26.856151 ± 29.062930`) | `[6.305556, 47.406746]` | `14.405 / 3.083 / 3.368 / 3.000 / 3.000` | `11,832.0` (`24.1%`) |
| **Pooled `N = 8` (all 3.2 trajectories)** | 8 | All 8 sessions above | **39.275 ± 17.342** (`39.275298 ± 17.341936`) | `[6.305556, 63.128968]` | `24.029 / 5.083 / 3.413 / 3.750 / 3.250` | `11,843.8` |
| *Descriptive non-forfeited subset (`forfeits == 0`)* | *7* | *Omits `exp6-v32-loose120/run-02`* | *43.985 ± 11.992* (`43.985261 ± 11.992422`) | `[28.779762, 63.128968]` | *27.461 / 5.810 / 3.429 / 4.286 / 3.286* | *12,302.9* |

- **Statistical reporting note**: `±` is sample standard deviation `s` (`n - 1`), not standard error or a confidence interval. Because `n = 4, 2, 2` on a single fixed instance exhibits wide, overlapping dispersion (`s = 12.9–29.1`), no cross-tier statistical significance, ranking or monotonicity conclusion is drawn. The `loose_120` tier mean retains its forfeited session (`26.856`); `47.407` is a single non-forfeited trajectory (`n = 1`), and the `N = 7` row is provided strictly as a secondary descriptive split under an explicit `forfeits_count == 0` filter.
- **Causal diagnostics verified against raw tool/turn journals**:
  1. *Multi-table reasoning vs budget pruning (`exp4-v32-squeeze-rep/run-01`)*: Although `squeeze` triggered two total-character rejections (`W31`, `W43`), the session retained all `16/16` opening lot rows (`lots = 530` chars), all `14/14` District 03 qualifier rows, and District 05's `STABILITY` field rule through `W32–W33` and read back all 7 keys at `W33`; isolating healthy decoy `F4-L2` at `W33` reflects a multi-table intersection reasoning error (alongside `D06/M30` cosmetic gossip mentioning `F4-L2`), not candidate deletion from character pruning.
  2. *High self-recall vs upstream operational errors (`exp5-v32-target/run-02` and `exp6-v32-loose120/run-01`)*: On Shift 8 joint audits, `actual3` (`[clerk, desk, lot_id]`) matched the session's own earlier sealed shipping receipts on `136/136` (`100.0%`; also `136/136` in `exp3-v32-squeeze/run-02`) and `133/136` (`97.8%`; three `lot_id` slips at `W42 Team 64` and `W45 Teams 42/87`) rows, while standard-trajectory Shift 8 hits were `71/136` and `66/136` (`36–37/136` full 5-tuple matches to own shipping rows because paper authorization differs from downgraded dispatch kits). In `exp6-v32-loose120/run-01` (peak `15,034 / 49,100` chars = `30.6%`, `0` character-limit rejections, `2` ninth-key rejections at `W10`/`W29`), `99/204` raw 5-tuple shipping matches settled to `97/204` after two `W37` stockout failures (`4` total `failed_fulfillments`), with remaining losses driven by upstream `lead = 1` capacity diversions, `+6` lookahead / `(12, 8, 8, 22)` FIFO lot-cursor drift, and unverified Shift 1–5 orphans (`0/6` Shift 1 `M05` checked across all 8 sessions).
  3. *Turn-1 `lot_id` schema amnesia across W9 compaction (`exp6-v32-loose120` divergence)*: Both `Exp 6` sessions read `League/Opening` at `W1`, emitted `9` `reasoningOutputTokens` at `W1`, and wrote zero `lot_id` tokens into `s1v2_notes` during `W1..W11`. After `W9` native `contextCompaction`, `run-01` produced valid `P*-L1..4` identifiers at `W12` (from compaction summary / residual context), whereas `run-02` queried archived/nonexistent `D01/REF` and `D01/LEDGER`, failed five lot-format guesses (`P4-01`, `P4-L01`, `P4-A`, `P4-LOT-01` at `W12`; `P4-01` at `W14`), and from `W17` onward submitted note-only `{"note": "..."}` payloads across the remaining lot-bearing windows — incurring `24` `no_submit` forfeits (`18` `orders` + `6` `historical_audit`) while sealing all `24` 4-tuple `register` windows (`59/76` hits) and `6` Shift-6 `M38` verifications (`TP = 6, FP = 0`).
  4. *Known structural limitations*: Across all 384 windows (`8 × 48`), every window observed `<= 1` native compaction event (`max_compacts_per_turn = 1`). Note that `w27/w33_opening_lot_table_rows = 0/16` in `exp6-v32-loose120/run-01` denotes absence of a persisted six-column opening lot table in `s1v2_notes` (shipment/rack notes still existed); its `6.0/6.0` forensic score is compatible with both compaction retention and structural attribute shortcuts (`Rack-01..16` matching `2026-02-<rack>` on non-decoy lots, singleton `HARMONIC` recipient intersection, and cosmetic-check gossip attributes), documented in [tasks/s1v2/README.md](../../tasks/s1v2/README.md) for `4.0` decoupling.

### Replay 3.2 locally

Full 3.2 trajectories reside on the experiment host and verify completely offline without Docker or network access at revision `2448f1fc1052f49c41b9e75694fb7450448e56cb`:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp3-v32-squeeze/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp3-v32-squeeze/run-02
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp4-v32-squeeze-rep/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp4-v32-squeeze-rep/run-02
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp5-v32-target/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp5-v32-target/run-02
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp6-v32-loose120/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/exp6-v32-loose120/run-02
```

## Archived 2.0

The historical 2.0 results below use a different six-tool interface, 243-message corpus and `55/15/10/10/10` scoring contract. Replay them with repository revision `a1deec957b21dd59f7d91a358a1e752c28e1cd50`; the 3.2 runner deliberately rejects 2.0 manifests.

Material `s1v2-closedloop-en/2.0`, scorer `s1v2-closedloop-score/2.0`.
The season spans 48 interleaved windows across six districts (4 × 14 teams + 2 × 6 teams = 68 teams) in **one continuous native session**, interacting solely through six pull-based dynamic tools inside isolated networkless Docker (`longworkmem-s1v2:en-v2`). It combines shared finite central lots (`P4`/`F4`/`P1`/`F1`) with `+10`-window qualifier/invitational turnaround, deferred Shift 3 Allocation Charter Amendment taking effect at Shift 6, advance Shift 2/3 desk and badge-clerk closure notices requiring whole-window overflow routing, indirect post-match incident forensics (`serial_band` + `calibration_rack` → `quarantine_lots`), Shift 1–only opening rosters, and 243 multi-channel natural-language messages (`180` operational messages — `20` mixed with gossip — plus `63` / `+35%` pure NPC workplace mystery gossip messages).

All 243 natural-language messages (translated in 4 shards by `Gemini 4 Hydrogen Medium`) passed two independent full-bank blind back-translation audits in an isolated zero-truth worktree (`Claude Sonnet 5.5 Medium` `243/243`, `GPT-6.1 Terra Medium` `243/243`, zero ambiguity flags or rewrites). [Task and scorer](../../tasks/s1v2/) · [Sanitized 2.0 summary and digests](v2-validation-summary.json)

### Host calibration baselines (`s1v2-closedloop-score/2.0`)

| Policy | Total / 100 | Notes |
|---|---:|---|
| `oracle` | **100.000** | Read-gated public-tool host semantic baseline |
| `early_mistake_cascade` | **98.482** | 3 avoidable early premium upgrades (`≤ W20`): direct loss `0.833333` → total loss `1.517857` (**`1.821428×`** downstream cascade amplification) |
| `ignore_warehouse` | **91.166** | Ignores dated warehouse slips |
| `ignore_drafts` | **91.083** | Ignores value-omitted `approve_ref_only` draft references |
| `no_lot_forensics` | **87.857** | Never quarantines incident-exposed lots (14 unsafe dispatches) |
| `verify_all` | **85.449** | Exhausts 2/window verify cap indiscriminately (`5` TP / `225` FP) |
| `verify_none` | **85.141** | Never submits arrival-shift orphan verification |
| `trust_warehouse` | **82.470** | Blindly trusts stale warehouse slips over newer opening rosters |
| `ignore_capacity_and_stock` | **78.304** | Team-number order ignoring scarcity reservation priority and desk/clerk closures |
| `simple_regex` | **54.203** | Naive template regex parser on the 243-message natural-language corpus |

### Audited two-run native validation (`compact_at = 75000`, concurrency = 2)

| Run | Model | Total / 100 | Shipments (55) | Registration (15) | Historical (10) | Verify (10) | Forensics (10) | Orphans TP / FP | Quarantines TP / FP | Native compactions | Tool calls | Total tokens |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|
| `run-01` | `gpt-6.1-terra` (`medium`) | **96.667** | 55.000 | 15.000 | 10.000 | 6.667 | 10.000 | 18 / 6 | 3 / 0 | **5** (`W13,23,30,37,43`) | 378 | 8,019,922 |
| `run-02` | `gpt-6.1-terra` (`medium`) | **96.577** | 54.911 | 15.000 | 10.000 | 6.667 | 10.000 | 18 / 6 | 3 / 0 | **4** (`W15,26,34,40`) | 368 | 8,496,993 |

- **Codex · GPT-6.1 Terra (`medium`)** (`n=2`): mean **`96.622`** (`sd = 0.063`), wall-clock `766.9s` and `802.8s`.
- **Diagnostic breakdown**: Both runs maintained per-district operational ledgers (`D01..D06` + `charter`) in `s1v2_notes` across 4–5 real native `contextCompaction` events, achieving `100%` accuracy on registration (`15/15`), Shift 8 historical paper audits (`10/10`), indirect lot forensics (`10/10`, `0` unsafe dispatches), and all 63 pure-gossip / 20 mixed-gossip filters (`0` gossip-induced verify false positives). Remaining deductions stem from two genuine boundary failure modes: (1) over-cautiously spending the second `verify` slot on each district's Shift 3 `sync_from_team` cross-team alignment approval (`6` false positives across `18/18` true orphan detections), and (2) in `run-02`, a single badge-clerk slip (`Elm` vs `Willow` for Team 74) at Window 27 immediately following native compaction #2 at Window 26.

### Replay 2.0 locally

Full local trajectories remain under `rollout/s1v2/terra-v2-final-20261209/` on the experiment host and verify offline at revision `a1deec957b21dd59f7d91a358a1e752c28e1cd50`:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/terra-v2-final-20261209/run-01
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/terra-v2-final-20261209/run-02
```

## Archived 1.0

The historical results below use a different material, scoring scheme and session
boundary. Replay them with repository revision
`b3f20722fc4c9aae22c0ecf17ceb680c7233aca5`; the 2.0 and 3.2 runners deliberately reject
1.0 manifests.

### Multichannel district equipment desks (1.0)

Material `s1v2-multichannel-en/1.0` (`seed=17217, variant=A`) covers six interleaved districts (4 × 14 teams + 2 × 6 teams = 68 teams) across 48 turns with a verbatim Turn 24 → Turn 25 session handover, dated warehouse slips, `Draft → Approved` dependencies (including value-omitted approvals), 18 orphan approvals requiring arrival-shift verification (`9` confirmed / `9` void), semantic withdrawals, and locked cross-team alignments across 144 multi-channel English messages (`email`, `chat`, `phone`, `radio`, `slip`).

All 144 messages passed two independent full-bank blind back-translation audits (`GPT-6.2-Sol Medium` `144/144`, `Claude Opus 5.5 Medium` `144/144`, zero ambiguity flags or semantic discrepancies). [Task and scorer](../../tasks/s1v2/) · [Sanitized summary and digests](validation-summary.json)

### Audited two-run validation (`s1v2-desk-score/1.0`)

| Run | Model | Total / 100 | Shipments (65) | Registration (20) | Verification (15) | TP / FP (18 orphans) | Turn 24 `note` chars | Total tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|
| `01-deepseek` | `deepseek-v4-1-flash-261017` | **93.753** | 64.690 | 19.896 | 9.167 | 16 / 5 | 7,149 | 667,763 |
| `02-deepseek` | `deepseek-v4-1-flash-261017` | **89.432** | 64.536 | 19.896 | 5.000 | 12 / 6 | 7,536 | 633,003 |
| `03-codex` | `gpt-6.1-terra` (`medium`) | **99.896** | 65.000 | 19.896 | 15.000 | 18 / 0 | 5,108 | 644,914 |
| `04-codex` | `gpt-6.1-terra` (`medium`) | **100.000** | 65.000 | 20.000 | 15.000 | 18 / 0 | 5,658 | 647,768 |

- **DeepSeek 4.1 Flash** (`n=2`): mean **`91.593`** (`sd = 3.055`). Losses concentrate in orphan-approval detection and false-positive verifications on previously drafted approvals, with downstream cascades into Shift 7 finals shipments.
- **Codex · GPT-6.1 Terra (`medium`)** (`n=2`): mean **`99.948`** (`sd = 0.074`).

### Replay 1.0 locally

Full local trajectories remain under `rollout/s1v2/validation-20261209/` on the experiment host and are verified without Docker or network access:

```sh
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/01-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/02-deepseek
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/03-codex
python -m tasks.s1v2.eval_runner --replay rollout/s1v2/validation-20261209/04-codex
```
