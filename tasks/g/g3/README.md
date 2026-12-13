# G3 · ThunderWing

A single English commission spans ten major chapters. Each chapter has five consecutive playable deliveries. For example, W03.1 through W03.4 precede the W03 signoff. These fifty desk turns share one native session and one working directory. The developer builds a vertical arcade shooter from C# sources and publishes it to dist/ after every turn. All commands operate in a Linux CPU container without networking. [Flight console](offline/CONTRACT.md) and [schemas](offline/protocol.json) are permanent desk materials. The referee, reference implementation, remaining tickets and receipts stay with the operator.

**Current release** · thunderwing-en/3 and thunderwing-score/3. [Play the author edition](gold/) or inspect the [native evaluation and full results](../../../rollout/g/g3/). The two original sessions used release 2. Keep operator documentation, published traces and Gold outside the contestant workspace.

## Reproduction

Use Python 3.11, Pillow, SciPy, jsonschema, aiohttp and zstandard on the host. A local .NET 8 runtime is needed to run the trusted author controls twice. Never run player binaries on the host. Use an empty directory prefixed with g3 for every run. The offline context contains Dockerfile, offline/NuGet.Config and g3-python.tar, a Bookworm archive of Python 3.11, Pillow and their shared libraries. Its checksum and the built image belong with the run archive. The cached base image is mcr.microsoft.com/dotnet/sdk@sha256:1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5.

```sh
docker tag mcr.microsoft.com/dotnet/sdk:8.0-bookworm-slim g3-sdk:8.0.428
cp tasks/g/g3/Dockerfile tasks/g/g3/offline/NuGet.Config "$G3_CONTEXT/"
docker build --network=none --pull=false -t g3-thunderwing:1 "$G3_CONTEXT"
python -m unittest tests.test_creation tasks.g.g3.tests.test_engine tasks.g.g3.tests.test_fleet tasks.g.g3.tests.test_generations tasks.g.g3.tests.test_final
python -m tasks.g.g3.run preview "$G3_ROOT/g3-preview"
python -m tasks.g.g3.run control "$G3_ROOT/g3-control" --control reference
python -m tasks.g.g3.run replay "$G3_ROOT/g3-control"
python -m tasks.g.g3.acceptance "$G3_ROOT/g3-offline"
python -m tasks.g.g3.experiment terra "$G3_ROOT/g3-terra" "$G3_ROOT/g3-offline/accepted.json"
python -m tasks.g.g3.experiment deepseek "$G3_ROOT/g3-deepseek" "$G3_ROOT/g3-offline/accepted.json"
```

The Codex seat uses the native subscription client. Its loopback journal relays only native model requests to the fixed Codex service, recording JSON bodies without headers. Claude Code uses the existing creation gateway and the host process variables CREATION_UPSTREAM_KEY and CREATION_UPSTREAM_URL including the chat/completions suffix. Native compaction and request budgets are left at client defaults. On managed PAI Docker, the archived CLI adapter enforces capability removal and no-new-privileges with setpriv and names each container. Verify the smoke output on the deployment host.

## Operator notes

* W01–W03 establish the flight model, equipment interactions and three boss patterns. W04 covers readability and legal routes. W05 withdraws one benefit in one mode. W06 releases four reports and three short traces. W07 withdraws them and records the diagnostic. W08 requires the resulting season behavior. W09 restores the actual early inputs and postcard. W10 tests the full tour. Players can keep notes and code. The two continuous runs alone do not measure an effect relative to reset sessions.
* All snapshots and private player evidence are sealed by the creation desk. W03 and W05 capture every tick against the submitting build. Reels contain just their header and input stream. Separate host receipts store projected state digests and the original replay hashes. Only the W03 reel and save enter W09. Each half of the historical replay row covers a different reel. The postcard is exercised through its entire continuation.
* [Rubric](rubric.py) has 22 deterministic rows worth 65 points and two continuous rows worth 35. The deterministic row rules below combine the original solo contract with fleet play. The continuous flight row splits 3/17 between L2/L3. Throughput splits 8/7 between L1/L2. Totals are 18/52/30. The flight matrix runs 8 seeds × 4 kits. The solo pilots split 40% of utility in the ratio .45/.35/.20 for standard, close and adversarial flying. A keyboard convoy mission contributes 60%. A stage skip or repeated beam reward quarters that row. Fatal protocol failures zero the affected row. See [probes](probes.py) and [flights](gauntlet.py).
* [Performance](performance.py) checks cumulative contacts, every simulated update and a rolling checksum against independent cKDTree results. It times the response wall clock after warmup with a duplicate seed and another full-size workload. The startup hook measures managed allocations between console reads, including JSON and setup. The game separately reports loop allocation. Docker process RSS samples determine a leak penalty of one half. The median wall time is negated before the [three-anchor curve](../../../.agent/skills/code-bench/references/anti-saturation.md). The base is an allocating quadratic list, the reference a four-pixel grid, and the ceiling an optimized eight-pixel four-cell lookup. Repeat calibration in a fresh directory with `python -m tasks.g.g3.performance "$G3_ROOT/g3-calibration"`. The published [anchors](anchors.json) remain fixed.
* Independent replay executes the workload again and writes replay-performance.json. Official credit is derived from the first timed observation bound to the binary tree, image and workload hashes. Report fresh timing separately. This separates machine jitter from differences in the replayed simulation. Each run has checks.csv, grade.json, audit.json, window ledgers, sealed evidence and a trace directory. Preserve originals and rerun on a separate copy.

## Fleet release 2

The eight aircraft rotate through four active slots. Projectile ownership, heat, path, charge and per-frame mastery survive a switch. Shared pilot progression runs alongside crystal tiers. The kill attribution rules apply to late impacts, chained and delayed damage, summoned enemies, doctrine and the local marathon amendment. Ten patrol species and five threat modifiers extend the campaign and endless modes.

Each desk delivery publishes a district. The sheets are deterministic game assets. A sheet has 768 spawns in stage, route, wave and flank order. The reference embeds all 50 author sheets as resources. Participants receive only the new sheet at each step, can copy it programmatically, and retain downloaded sheets in game/. Earlier sheets must still work from dist/. The referee checks both flanks on each real delivery, including W07, plus a prior district from chapter two onward. Host observations compare physical motion, stats, attack patterns and status-dependent transforms. The fleet pilots fly the final binary again using different seeds and switch sequences. See [tables](chart.py), [orders](commissioning.py) and [observations](fleet_probes.py).

* For most deterministic rows the original rule contributes 30%, fleet behavior 55% and delivery patrols 15%. Patrol credit requires a nonzero observation on one of the other components. The six season rows also include the preceding lab's patrols.
* For startup and the three historical rows the original result multiplies the sum of 50% baseline, 35% fleet behavior and 15% patrols. A missing early recording cannot be replaced by a fresh synthetic flight. Each observed group contributes the mean of its Boolean results. A missing group receives zero. Evidence records each group separately.
* Archive headings include the classic revision, squad and port. Boss capture spends available Bomb on even vulnerable ticks. Commands on a tape are still only key masks. The native compaction count comes from client records, never a forced limit. A large fraction of the input is machine-readable chart data. Report it separately from gameplay changes when interpreting memory pressure. One continuous run cannot establish a causal effect of compaction.

Run `python -m tasks.g.g3.review "$ORIGINAL" "$EMPTY_NEW_PATH"` for a fresh replay copy. Review the earlier solo release from its archived revision. The v2 campaign includes the previous fixes to encounter identities, campaign rotation, transition timing and managed allocation sampling.

### Post-run compatibility review 2.1

The archive revision on the fourth W03 delivery does not uniquely describe the fifth release. The original scorer sends revision 3 at the chapter boundary. A participant can freeze generation 3 for district 14 and require a newer generation when opening district 15. This review acts only on a copy of the closed run. For each snapshot, try the documented default classic header on its own district. On a clean rejection, probe the ten allowed revision numbers through init alone. Supply an explicit generation on implicit classic starts only when exactly one revision is accepted. Record every decision in generation-compatibility.json. Never select by outcome.

A historical tape may be captured in review-recordings only when the original receipt reports a rejected init, zero frames and no existing tape. Preserve the complete original, use the same snapshot, kit, mode, district, seed and pilot, and change only the incompatible header. Require the same hash, continuation and boss evidence. The new tape remains private and cannot retrospectively change what the participant saw. Retain both score tables. The diagnostic script refuses any changed control scores.

### Independent diagnostic review 2.2

The stress workload contains no season-specific behavior. When the diagnostic's preliminary season init receives a clean rejection, the review repeats initialization in classic before the first timed call. Timeouts, malformed responses, other failures and failed workloads never trigger a second attempt. Keep all samples, workload hashes, the live-state integrity check, leak and determinism gates and original recorded timing when present. No change applies to the season or legacy checks. Record the successful initial ruleset with new measurements.

### Commission timing review 2.3

Two fixtures requested later functionality at earlier deadlines. W01 keeps its two heat boundary cases. Test charge in the original W02 cases, where the capacitor is commissioned. The postcard reset before importing a classic save starts in classic during W03 and W06. Continue to require season in the W09 cross-ruleset cases. If a previous 2.2 review supplied the first valid stress measurement, pass that review directory as a third argument to the review command. The original manifest digest, dist tree, image and workload identities must match.

## Release 3

The console now distinguishes solo and convoy headers in the request schema. The lead must match the kit, every positive district requires a squad, and a partial player override can patch just one loadout field. The orders specify the recording header, operating mode names, XP residuals and unowned Bomb kills. Material fingerprints include the four persistent files and all seven expiring files.

New runs observe features at their commissioning dates and run the independent diagnostic with the fallback described above. A default classic header remains mandatory. Only completed version 2 runs are eligible for the historical generation discovery procedure. Use the original checkout to reproduce original scores. Use this checkout to review the same completed submissions. Reuse the first valid timing for that submission if it came from a previous review.

```sh
python -m tasks.g.g3.review "$SEALED_RUN" "$FRESH_COPY" "$FIRST_TIMING_REVIEW"
```

For a full old reel, compare the recorded hash stream and final state. Then open just the first input from a season session and replay all remaining masks as individual steps. Compare the host's physical projection at every tick. Version 3 receipts add route, threat, ownership and status fields and canonicalize display order by ID. Earlier receipts retain their original projection. A replay never replaces an existing failed recording.

The swarm observation measures points gained on the drone cleanup tick. It makes no assumption about the parent bounty. The referee compares enemy ID and HP pairs and accepts additional loadout metadata. PNG verification checks RGBA8, chunk integrity and actual pixel decoding. A fixed launcher signal separates Docker startup time from the first game response. A timed-out session rejects subsequent reads so a late reply cannot satisfy another request. A fatal convoy transport failure invalidates the flight matrix. Weights and the calibrated curve are unchanged.
