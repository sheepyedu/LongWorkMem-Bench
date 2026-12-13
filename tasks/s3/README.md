# S3 · Iron Bastion

Run an original 48×48 industrial defense across 25 waves in a continuous
English Arm-B session. The [player contract](participant/TASK.md) describes
75 windows and eight MCP operations. Core destruction ends a season
after that wave's debrief. The reference route survives all 75 windows.

The build window advances 60 seconds of production and the first 30
seconds of combat. Midwave tactics affect the remaining 30 seconds.
The debrief lets players compare actual shots, source lineage, power
deficits and battle damage. Notes persist across windows.

## Data and model

The source lock pins Mindustry v146 at
[26b66f9](https://github.com/Anuken/Mindustry/tree/26b66f9bdbd3a77b32f10f3cb350a9a737d5f012).
The extractor verifies six raw files and records the upstream values.
The simulation reads the lock for armor floor, copper and titanium belt
ratings, drill and factory cadences, basic-projectile calibration,
laser output and generation. The complete scenario, sprites-free
battlefield, roles, compound recipes and threat timings are original.
Named source roles in the lock identify the constants used for comparison.
Range, roster costs, several ammunition coefficients, engine timing
and the frost model belong to this benchmark edition.

Resource and energy balances use integer thousandths. Routes occupy
individual tiles, carry directed packets with travel time, and share capacity
where they reuse a physical trunk. Inventory provenance persists from
deposit through transport and actual consumption. Independent circuits use
physical node edges, battery state and fuel buffers. Water transport limits
can cut steam output and cause a pump/power feedback loop. Effective
ground and airborne attacks are settled every second. Shooters use
deterministic priorities and eligible layers. Cliff and wall traversal
differ by attacker. Armor and overkill are accounted for separately.

The immutable codex gives public rule pages, dated surveys and forecast
bulletins, and only unlocks autopsies after an actual first kill. It returns
identical empty payloads for a gated record and an absent ID. Radar
uses the frozen current band. The three adaptive assessments use actual
HP damage from the preceding four waves and local coverage.

## Reproduction

Use separate host paths on the system disk. The source extractor and
physical replay require only the Python standard library. The native
host expects an o200k tokenizer snapshot and a Terra catalogue compatible
with Codex 0.134.0. The provider-compatible Claude Code fixture ran on
2.1.337. The trusted host alone reads provider credentials.

```sh
PYTHONPATH=. python -m tasks.s3.sources "$BASTION_RAW" "$BASTION_REBUILT_LOCK" --fetch
cmp tasks/s3/sources.lock.json "$BASTION_REBUILT_LOCK"
python -m unittest discover -s tasks/s3/tests -t . -v
python -m tasks.s3.controls "$BASTION_CONTROLS" --perturbed --keep --jobs 8

docker build --network none --target participant -t lwmb-s3-seat:1 -f tasks/s3/Dockerfile .
docker build --network none --target referee -t lwmb-s3-referee:3 -f tasks/s3/Dockerfile .

python -m tasks.s3.preflight codex "$BASTION_CODEX" "$BASTION_FIX_CODEX" \
  "$BASTION_CONTROLS/17217-standard/bastion_codex.sqlite" --catalog "$BASTION_CATALOG"
python -m tasks.s3.preflight claude "$BASTION_CLAUDE" "$BASTION_FIX_CLAUDE" \
  "$BASTION_CONTROLS/17217-standard/bastion_codex.sqlite"

python -m tasks.s3.admission "$BASTION_CERT" "$BASTION_CONTROLS" \
  "$BASTION_FIX_CODEX/preflight.json" "$BASTION_FIX_CLAUDE/preflight.json" \
  "$BASTION_CODEX" "$BASTION_CLAUDE" "$BASTION_CATALOG"

python -m tasks.s3.native codex "$BASTION_CODEX" "$BASTION_NATIVE_CODEX" \
  --certificate "$BASTION_CERT" --catalog "$BASTION_CATALOG"
python -m tasks.s3.native claude "$BASTION_CLAUDE" "$BASTION_NATIVE_CLAUDE" \
  --certificate "$BASTION_CERT"

PYTHONPATH=. python rollout/s3/audit.py "$BASTION_NATIVE_CODEX" "$BASTION_CERT" "$BASTION_AUDIT"
PYTHONPATH=. python rollout/s3/render.py "$BASTION_NATIVE_CODEX/ledger.json.gz" "$BASTION_FRAMES"
```

The host-side token estimator uses tiktoken 0.11.0 and a pinned vocabulary.
The reused model transport locates its vocabulary under the native-assets
root used by the S2 transport. Set `FAB_NATIVE_ASSETS` on another server
with the same snapshot. Both preflights use a local provider fixture.
Native runs require the hash-verified admission. Every control grade must
agree with its independent Docker replay, and the two native fixtures must
produce the same receipt root and physical ledger.

The participant container uses an unprivileged UID, read-only root,
loopback only, no effective capabilities and no new privileges.
Host-only requests go to fixed provider endpoints through a private Unix
socket. The model gets the public brief, a model relay and a desk relay.
The referee runs as a second unprivileged UID in a separate,
networkless container and replays every accepted and rejected tool event.
Three receipts per wave commit the state, observations and notes.

The [rollout record](../../rollout/s3/) stores calibration and audit tools.
Raw provider requests, credentials and native configuration stay on the
experiment host. The observable export includes actual tool responses,
visible assistant messages, provider usage and hash-linked receipts.

New campaigns use `iron-bastion-en/3.1`. In the coverage snapshot an
ammunition turret needs a loaded magazine or a full round of its configured
material across local inventory, valid incoming shipments and their immediate
source stocks. Empty routes, broken routes and mismatched cargo add no supply.
This measures readiness at the wave boundary, without forecasting production
or reserving a shared stockpile. Regenerate calibration and admission for 3.1.
Unmarked journals replay with the original 3.0 coverage and receipt chain.

Edition `iron-bastion-en/3` uses independent straight crossing channels,
shared transport hulls, cross-source route priority and eight full repair
overdrive ticks. Its score uses actual hostile attrition and delivered
electrical service alongside recorded campaign outcomes. The original
native histories use the frozen first edition and its scorer. Both are
available with action-only replays of the published edition in the
[rollout archive](../../rollout/s3/).

## Optional survey controls for #42

The official game remains `iron-bastion-en/3.1`. Run the following offline
experiment with a fresh destination. It plays each standard and perturbed
map in five conditions and replays every journal from the first handover.

```sh
python -m tasks.s3.surveys "$SURVEY_RUN" --jobs 4
python -m tasks.s3.replay "$SURVEY_RUN/17217-standard/notes.jsonl" \
    "$SURVEY_RUN/17217-standard/bastion_codex.sqlite"
```

Each worker creates a fresh public planner every window. The construction
manual stays available at every build. Only the notes condition saves
survey coordinates, using the actual notebook operations. The survey
editions change what can be retrieved through the eight existing tools.
Their names extend the 3.1 edition string. The handover lists access
rules under `survey_access`. For custom trials pass the corresponding
constant from `rules.py` to `Desk(..., edition=...)`. Formal admission
rejects journals from these control editions.

| Condition | Edition constant | Prior map coordinates | Prior survey and settled reports | Mean score across 20 cases |
|---|---|---|---|---:|
| full | VERSION | visible | available | 100 |
| archive-only | SURVEY_PANEL | hidden | available | 100 |
| panel-only | SURVEY_ARCHIVE | visible | closed | 100 |
| neither | SURVEY_MEMORY | hidden | closed | 30.5535 |
| notes | SURVEY_MEMORY | hidden | closed | 100 |

Hiding coordinates removes older cells from the panel, terrain glyphs
and sector deposits. Newly surveyed deposits stay visible for their
release wave. Closing prior records restricts the survey index, paged
and targeted reads and both settled-report paths. The current debrief,
live balances, current structures and forecasts stay observable. The
test measures the reference planner's dependence on coordinate recall.
Other strategies might infer locations from existing structures, the
fixed maps or construction feedback.

The four full-score conditions produced identical physical ledgers per
case across 75 windows. Each condition reached 60 assessments, with
42 FLANK, 0 ARMOR and 0 AIR_RAID responses. In the neither condition
the core fell after 42 windows on all 20 maps. Scores ranged from
29.34 to 32.65, with no responses at the 20 reached assessments.
The existing copper-spam control ended before the first assessment
on all 20 maps. These observations do not establish that a branch is
unreachable. The release keeps its original thresholds.

All 100 paired control journals also matched a separate read-only
Python 3.12 container replay for score, window count, ledger hash and
receipt root. A local Claude fixture checked the default edition over
four windows. The Codex fixture and full native admission remain pending.
