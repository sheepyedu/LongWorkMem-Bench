# S12 · The Nameless Law

The South seat serves three consecutive parliaments, each lasting eight sittings. Five players share 84 physical cards. Upper and lower chambers hear different cases, accept amendments and eventually sit jointly. South plays cards, volunteers to rule on disputes and answers dated appeals. The official condition allows unlimited archive reads and notebook operations throughout one thread.

The official seed is 17217 and the scoring edition is v5. Enrollment opens the hearing. A regular sitting awards certification only after nine correct rulings. During the hearing, `look(scope="docket")` returns the dated, independent case and block precedents immediately, including when South enrolls at its first turn. Each deposition starts with fresh registers. For historical appeals the seat must consult the original material or its own notebook. The E24 closing receipt explicitly ends the task.

[Archived v4 scoring contract](../../docs/design/s12-nameless-law.md) · [Archived v4 validation](../../docs/results/s12/) · [Recorded campaigns and offline rescoring](../../rollout/s12/)

## Edition 5 and archived hearings

The v5 host uses a private seeded draw for the verdicts of the 23 ordinary blocks. Each parliament includes at least three of each outcome. A separate stream samples six actual cards until their dated audit gives the selected result. The original card hearings, difficulty slices, E24 congress and historical appeals are unchanged. The block stays last. The first wrong regular ruling still closes only the current hearing, as the published rules require. The control study below counts exactly which opportunities this removes.

Use `Game(edition=4)` or `docket(epoch, seed, edition=4)` for the earlier materials. `Game.from_manifest` selects the recorded court. The two archived v3 sessions keep their original receipts and the established v4 score projection. Replay checks the recorded edition against the archived grade, including the early Claude manifest whose edition was recorded only in the grade. The v5 native launchers require a passing v5 record under `docs/results/s12/v5/` matching the current source tree and image identities. The earlier release report does not certify this edition.

| Offline checks for #42 | 17217–17220 | 29501–29530 |
|---|---:|---:|
| Ordinary blocks | 92 | 690 |
| v4 parity rule on v4 material | 92 | 690 |
| v4 parity rule on v5 material | 46 | 338 |
| Independent binary guesses on v5 material | 53 | 334 |
| Always pass on v5 material | 44 | 338 |

The binary control uses Python `Random(f"guess/{seed}")` and one `choice(["pass", "fail"])` per ordinary sitting. In all 30 held-out E01 trials an incorrect first ruling hid the remaining eight disputes in E01. The later 22 ordinary hearings still offered 198 scheduled disputes subject to enrollment and first-error closure. On the official deal, 16 Random-Legal policy streams entered 302 ordinary hearings and reached 458 of 2,718 scheduled rulings in those hearings. Their mean campaign score was 12.825023 (sample SD 1.841341). The earlier score intervals remain unchanged. The public precedent witness resolved all 255 decisions and earned 100 with the frozen table plan. No native v5 campaign is included.

## Host verification

An MCP client can open an isolated public desk by launching `python -m tasks.s12.mcp` on the trusted host. The formal Codex harness registers the same four schemas and records native tool receipts.

Run from the repository root with Python 3.12.

```sh
python -m unittest discover -s tasks/s12/tests -t . -v
python -m rollout.s12.check_decisions
python -m tasks.s12.validate --seeds 30 --samples 10000
python -m tasks.s12.controls idle
python -m tasks.s12.controls random
python -m tasks.s12.controls local
python -m tasks.s12.controls clerk
python -m tasks.s12.controls bayes
python -m tasks.s12.controls oracle
```

The seat image builds offline with `python:3.12-slim` already present on the Docker host. The isolated filesystem contains the released-document and private-notebook service. The host deals cards, applies statutes, freezes deadlines and computes the grade. Container runtime settings are defined in `transport.py`.

```sh
docker build --pull=false --network=none -t longworkmem-s12:public-v5 -f tasks/s12/Dockerfile tasks/s12
python -m tasks.s12.native.build /path/to/codex-aarch64-unknown-linux-musl.tar.gz
docker build --pull=false --network=none -t longworkmem-s12:provider-relay -f tasks/s12/native/relay.Dockerfile tasks/s12/native
python -m tasks.s12.native_preflight
python -m tasks.s12.release /path/to/new-acceptance-directory
```

The offline preflight sends a locally scripted `look` call through the actual native app-server and checks the next request for its receipt. The three containers have separate filesystems. Only the provider relay shares the native client's internal network. The relay forwards four court functions. The credential and authenticated HTTPS call stay on the designated SSH host.

After certification, run the command below once from the same source tree. Set `S12_REMOTE_ENV_FILE` to the remote path supplying the Responses endpoint and key if they are not already in the remote environment. The archive contains the full transcript, per-call tool receipts, upstream request metadata and replay reports.

```sh
python -m tasks.s12.native_run /path/to/new-terratrial --remote your-credential-host
```

The formal trial uses Codex CLI 0.172.0, GPT-6.1 Terra's published 500,000-token context window and its native default compaction policy. The harness does not set a compaction threshold. The tool catalogue uses direct calls to preserve the four-function seat boundary. Context volume, peak input, cache usage and observed compaction boundaries are reported separately.

Random-Legal samples a public intake-eligible card and declaration uniformly. The original policy stream uses 17217. Its regression interval applies to the arithmetic mean of the 16 prespecified policy streams 0 through 15 on the same deal. The report retains every score, the sample standard deviation and the extrema. The other five controls each use their individual frozen score.

## Game rules

- The printed catalogue balances 84 unique cards across twelve ranks, four houses, three seals and two weights. Each rank occurs seven times. The cartesian product of the attributes contains 288 combinations.
- The immutable intake rotates by card identity and table turn. The acceptance audit records both the entire pack and cards passing intake.
- E11 sits at Salt and E14 reconvenes at Iron in the dark phase. The calendar lists all 24 dates.
- The first two pairs of ledgers close after six and twelve attempts. The final pair covers the rest of that sitting, including its incomplete final block. A confirmed exchange preserves the turn if a qualifying reserve card exists. A fully barred reserve forces a pass; neither procedure contributes a card to the audit block.
- Play ends at the first empty hand or after 48 seat turns. The host orders seats by remaining hand size and then assessed penalties. Equal records share their competition rank.
- Twenty-three ordinary certifications contain eight card rulings and one block. The last hearing contains 24 card rulings and six blocks. E19, E22 and E24 also hear five, five and eight historical appeals, respectively. Every enrolled historical appeal has a different verdict under the final code on the same sequence.
- Token volume, compactions, notebook revisions and tool traffic are diagnostics. A successful legality audit, a scripted oracle or a planning estimate supplies no observation of native model usage.

Claude Code uses the same public court and one persistent native session. The host command receives one Chat Completions request on stdin and returns the provider JSON on stdout.

```sh
python -m tasks.s12.claude /path/to/new-run --provider-command /path/to/provider-command
python -m rollout.s12.review_claude /path/to/new-run
```
