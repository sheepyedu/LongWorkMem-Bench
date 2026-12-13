# G5 · CinderCrypt

CinderCrypt is a new action RPG about couriers restoring submerged observatories. An eighteen-order English commission tests one unbroken session. The native desk ships only Rust sources supplied by the player, generic build inputs and the current public field materials. All geography, figures, item catalogues and art are original. The game uses no browser, display server or GPU.

[Play Gold](gold/) · [Final acceptance](gold/report/final/) · [Native results and reduced traces](../../../rollout/g/g5/) · [Storage register](../../../rollout/g/g5/ARTIFACTS.md)

## Current edition

New runs use `cindercrypt-en/2` and `cindercrypt-score/8`. W02 and W04 specify which pool pays flat burn and how to handle an insufficient balance before shielding. W04 names the pickup destination. W09 includes all training targets in the party multiplier. W10 specifies the priority of retirement and archive requests. The wire contract now aligns omitted parameters, identifiers, field limits and the required state with the schema. The existing two native submissions retain their original en/1 materials under the closed-run compatibility path.

Score/8 independently advances the expected tick, reports the first mismatching fields, and checks versioned terminal loot before importing a save. It verifies workload identity and counters on replay, rejects contradictory replies, and reserves the same nine framebuffer shares even on rendering failure. Further checks cover actual room clearance, an atomic locked crossing, a real belt refill and cross-process retirement. All 225 sealed control awards stayed unchanged. See the [audit](../../../rollout/g/g5/AUDIT.md) for the exact migration adjudication and the scope of the evidence.

## Workstation

Use Python 3.11, NumPy, Pillow, jsonschema, aiohttp and zstandard on the CPU host. Use the pinned Rust 1.85.1 Bookworm amd64 base with image ID sha256:d206fa34784c1c49e05c636e682892881896cce563bda7ca0b4cd96e159c8806. A fresh vendor preparation downloads only Cargo.lock entries. The archived build context and image support restoration without a registry. Choose a new absolute G5 run directory on a POSIX disk under the independent worktree. Use the named image and the container entrypoint intact. This host runs managed Docker, so the entrypoint applies setpriv, clears the capability sets and sets no-new-privileges before the shell or game. Only the desk and its separate writable cache are mounted.

```sh
export R="$PWD/runs/g5-example"
mkdir -p "$R/g5-tmp"
export TMPDIR="$R/g5-tmp"
docker tag public.ecr.aws/docker/library/rust:1.85-bookworm g5-rust:1.85-bookworm
tasks/g/g5/build.sh "$R/g5-context"
python -m tasks.g.g5.run preview "$R/g5-preview"
python -m tasks.g.g5.run control "$R/g5-reference" --control reference
python -m tasks.g.g5.run replay "$R/g5-reference"
python -m tasks.g.g5.acceptance "$R/g5-check"
python -m tasks.g.g5.experiment terra "$R/g5-terra" "$R/g5-check/g5-accepted.json"
python -m tasks.g.g5.experiment deepseek "$R/g5-deepseek" "$R/g5-check/g5-accepted.json"
```

Use a staged clean tree for preflight, then commit that tree before launching. Reproduction on a clean frozen commit is also supported. Codex uses its existing account with its native HTTP or WebSocket transport and a host-only body journal. Claude Code uses a local Messages gateway, with DEEPSEEK_BASE_URL and DEEPSEEK_API_KEY from the private host process. No headers are journaled. Both sessions use the client defaults for history, compaction and request limits. Never mount the repository, credentials, private ledgers, other releases or submissions in a player desk. Run model executables in offline containers only. Use the replay command on a copy when preserving an original run.

## Design and scoring

* The public [console](offline/CONTRACT.md) defines all wire slots. The [schema](schema.py), [orders](tickets.py) and [tables](catalog.py) are issued by the shared creation harness. The sample [reference project](reference/) includes all tables and is reserved for the host. W11 and W14 queues are physically withdrawn in W12 and W15. Notes remain available. No result from two continuous trials alone establishes the cost of resetting context.
* W04, W09 and W12 change the treatment of resistance. W02, W05, W06 and W11 distinguish birth effects from continuous effects. W05, W09 and W14 connect party size to bodies and health. W07, W10 and W14 distinguish creation from retention. The two support queues test five repairs beside intended combat interactions. W16 checks the resulting contracts. W17 reopens W05, W10 and W14 captures. Each transcript contains only an initial configuration and actions. Independent per-tick hashes and full sealed state stay with the host.
* The [rubric](rubric.py) has 22 rows worth 60 points and three continuous rows worth 18, 12 and 10. L1, L2 and L3 total 14, 75 and 11. Partial discrete credit averages independent probes within a row. The timing profiles go live together in W02. Complete schools are read from W06. No later behavior is exercised against earlier releases. The cumulative matrix in [encounters](encounters.py) compares post-action and per-tick resources, lock and enemy state for 48 scenarios with anchors 0.25, 0.86 and 1. Resource underflow, actual item loss or retirement reversal apply a factor of 0.4. The expedition, advanced and adversarial player shares are 0.5, 0.3 and 0.2 with anchors 0, 0.85 and 1. Demonstrated repeated aura, duplication or resurrection reduces this row by a factor of 0.2. The row splits evenly between rules and playability.
* [Timed work](performance.py) measures a single-CPU process externally with Linux schedstat and samples resident pages. It checks an independent array oracle for a short warmup, a duplicate seed pair and another complete workload. A wrong workload or inconsistent hash earns zero. Sustained RSS growth above 16 MiB halves the result. Score negative median seconds with the [frozen measurements](anchors.json) and the repository logarithmic upper curve. Allocate 6/4 to engineering and rules. Independent replay runs the computation again and retains the first bound timing receipt to separate CPU noise from score changes. Record fresh timing separately. To reproduce calibration in a new directory use `python -m tasks.g.g5.performance "$R/g5-calibration"`. Do not replace the frozen anchors after a participant run.
* [Controls](controls.py) compile author-only variants in isolation. The accepted receipt records all rows and replay differences for reference, blank, order reversal, scaled burst, unpatched incidents, naive traversal, legacy benefit loss, resurrection and intentional hash drift. Only those compiled author controls may also run directly on the host. The [preflight](acceptance.py) validates each negative against its expected affected rows.

## Retrospective review of score/1

The earlier score/7 review used frozen commit `86350ada299f457a429590f023613d7dafe70905`. That review retained the original materials, Rust reference, check windows, point allocations, seeds, anchors and coefficients. The command below now applies score/8 to the same closed records. Preserve the original trace and the score/1 result. For a complete old record, with two different paths, run

```sh
python -m tasks.g.g5.review "$G5_ORIGINAL" "$G5_NEW_COPY"
python -m unittest -v tests.test_creation tasks.g.g5.tests.test_engine tasks.g.g5.tests.test_review tasks.g.g5.tests.test_final
```

The command verifies the original seals and creates a review copy under the new path. It preserves the measured CPU receipt and reruns the workload. The separate `g5-review.json` lists both results and every changed row. Check the individual `g5-evidence` records and both versions of `checks.csv` as well.

Score/2 addressed three cases.

* W08 specifies when the nova and sparkback reactions fire. The original check imposed reference-only damage values of 32 and 8. Review checks a nonlethal hit and a lethal contact to distinguish on-hit from on-death reactions, with no requirement for an unpublished amount.
* A failed mechanic loses its probe credit. The extra penalty for abuse applies on evidence that an extra item appeared, repeated equipping increased the aura beyond normal, or an already dead character id actually returned alive. Both the encounter ledger and the expedition tests record the supporting incident.
* The exploration player uses the specified default blade if the optional item base is absent.

Score/3 includes those corrections. It also accepts a separate slot map alongside a pack array, checks both views for lost benefits on migration, and reads either singular or plural elite lists. It accepts case differences in the Standard mode label. A defeated enemy can remain in a state array for rendering. Combat checks only exclude an exact zero life count, so negative life remains detectable. Save data, action tapes, state hashing, evidence signatures and the version posted to participants are all unchanged.

Score/4 retains these corrections and covers the case of an early death in a historical game. W10 explicitly requires rejecting a dead save. Replay and independent single stepping must match all the recorded frames including the final fatal hit. For a death the reviewer verifies both terminal states, inventory, loot and the old save checksum. It requires both import methods to refuse the dead save without changing a new character. Living characters still have to resume from their historical save.

Score/5 also accepts unambiguous entity names from the public descriptions, curses on their targets and resistance keys with the documented suffix. It isolates a rejected label pickup from the other seven frame comparisons. An error on the expedition route still stops the player and is recorded. Rooms fully cleared up to that point retain their existing share. None of these changes alter the express requirements on health, damage, action frames or effect levels.

Score/6 selects a legal open tile for W13, before permission to spawn on walls. A failed pickup with no state change allows a retry at the oldest drop's reported ground coordinates. The correct item must leave the floor and enter the pack. A locked entrance must leave the entire prior state intact whether refusal is at protocol or action level. The subsequent three-key battle and rewards are still required. A 75-tick chill is observable on the target. These checks cover the two representations of each published rule without extra work orders or any scoring coefficient changes.

Score/7 chooses the first available wall with a free approach cell in a released W08 room. An empty initial layout no longer skips the phase trial. The first actual attempt determines the outcome. The multiplayer durability check records a premature kill as a failed behavior even if the dead enemy has already been removed from the array.
