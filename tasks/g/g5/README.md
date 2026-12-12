# G5 · CinderCrypt

CinderCrypt is a new action RPG about couriers restoring submerged observatories. An eighteen-order English commission tests one unbroken session. The native desk ships only Rust sources supplied by the player, generic build inputs and the current public field materials. All geography, figures, item catalogues and art are original. The game uses no browser, display server or GPU.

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
