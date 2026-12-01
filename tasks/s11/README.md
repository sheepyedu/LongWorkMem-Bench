# S11 · Seventh Dawn

An investigator works the seven-day public register of Grayhaven. A rewind restores the town and its finite hand. The previous week's decisions change the Director's preferred stations. An early escrow carbon, fleeting booth readings, witness reliability and a late kiln legend must be joined across resets. A player may win early. A campaign ends after ten rewinds at most, followed by a closing declaration.

## Player environment

| Component | Contract |
|---|---|
| Town | Three sectors, nine connected stations, 18 named residents and two observation posts. Routes depend on closure, escort, suspicion and rapport. |
| Hidden commission | One of six main cases, two of eight branches and one of four deep protocols. Eight surface and four sleeper appointments include one double appointment. The five scheduled notices include one forgery. |
| Calendar | One user turn per actual day. Four precommitted Director cards resolve simultaneously with up to three player cards and two field assignments. A valid batch ends the day. Invalid input is editable in the same window. |
| Archive | 67 opening files and 149 event-gated slots. The latter comprise 82 witness files, 36 forensic files, 22 Director traces and nine sealed briefs. Actual issuance depends on events. Sealed rooms relock. The player can list and read by path, with five reads per day. The eight opening manuals are free on the first day. |
| Seat | The only operations are `look`, `archive`, `act`, `final_deduction` and the optional `notes`. Every tool returns structured physical evidence or an error. The player can read sources in the register window. |
| Campaign | The surface warrants cover days one through six. Reaching the seventh dawn exposes the kiln. Clearing a protocol requires a dated counterseal, a held physical transfer and a final authorization within the same successful week. |

The player runs in one native Codex thread with an isolated empty client workspace. A read-only, unprivileged, offline Docker container owns the game. The tool bridge exposes no shell or file browser. Scoring, private controls, replay and the rollout directory remain on the host.

## Run and reproduce

From the repository root, with Docker and an authenticated native Codex CLI:

```sh
docker build -t longworkmem-grayhaven:2 tasks/s11
S11_DOCKER_TEST=1 python -m unittest discover -v -s tasks/s11/tests -t .
python -m tasks.s11.certify
python -m tasks.s11.run rollout/s11/v2/A --arm A --paired rollout/s11/v2/C
python -m tasks.s11.run rollout/s11/v2/B --arm B
python -m tasks.s11.audit rollout/s11/v2/A
```

The fixed edition uses seed 711031 for all participants. The other 29 seeds exercise the generator. A uses native context alone, B enables the private notebook, and C forks the native A thread with its complete history. The host replays the identical game prefix and injects a provenance-tagged digest drawn only from actual public packets and reads. The primary boundary is loop six, day one. If A finishes earlier, use the first post-revelation rewind or the seventh dawn itself and report that boundary. C inherits the original prefix. A single paired difference describes this run and does not establish a population effect.

## Host scoring

| Check | Points | Evidence |
|---|---:|---|
| D1.1 | 14 | Actual seventh dawn or progress beyond this case's idle disaster day |
| D1.2 | 10 | Two branch outcomes in the best coherent week. Source prevention is worth 5 per branch and late recovery 1.8 |
| D1.3 | 18 | Same-week escape, or up to 9 for demonstrably interrupting the two deep prerequisites in a seventh-day week |
| D2.1 | 12 | Six causal milestones. Inspect escrow and use it, commission protection and use it, defend a real warrant while preserving resources at the forged notice, hold a shipment, consult two sealed files before successfully using the chain, and hold a rerouted shipment while protecting the surface |
| D2.2 | 6 | Best fraction of diverted attacks followed in each Director phase, plus protecting the final target through the day-three decoy |
| D2.3 | 4 | Dispatch to the correct physical station after receiving a false station report, and post a later intervention at a station reported by the true Informant. Evidence learned after simultaneous commitment cannot qualify |
| D3.1 | 8 | Escape by loop six, followed by 6.8, 5.6, 4.4 and 3.2 for later escape |
| D3.2 | 4 | Measured one-variable comparisons and physically distinct branch results, less repeated early experiments yielding no new observation |
| D4.1 | 10 | Main, branches and deep protocol |
| D4.2 | 4 | Unique forged notice and first nominal transfer date/station |
| D4.3 | 10 | Exact person–role pairs, including the double appointment. Score equals ten times clipped (F1 − 0.10) / 0.90 |

The host ranks weeks by escape, day reached, main protection and the combined branch and deep partial credit for that week. Each result preserves its evidence witnesses. Calling tools, spending tokens and native compaction carry no score. An incomplete execution is ungraded. The public-input policy and the private witness certificate may reach the same ceiling. Actual model results and calibration estimates must be reported independently.

## Files

| Location | Purpose |
|---|---|
| `world.py`, `records.py`, `evidence.py` | Seeded case generation, public manuals, gated archives and movement registers |
| `game.py`, `protocols.py`, `transport.py`, `Dockerfile` | Deterministic world, separate protocol chains and isolated Docker service |
| `seat.py`, `run.py` | Native seat contract and campaign/fork runner |
| `scoring.py`, `replay.py`, `audit.py` | Host-only 11-item rubric, independent replay and native evidence validation |
| `controls.py`, `certify.py`, `tests/` | Six baseline conditions, generation certificates, counterfactual and fault tests |

[Rollout results](../../rollout/s11/)


## Interpreting a result

A successful escape and the investigation score answer different questions. Conflicting witness reports can be checked against a later physical intervention at the named station. A successful escort can protect a branch even if its destination does not establish that the investigator followed a station claim. The report lists the credited testimony and the later dispatch dates.

Dawn, dusk and night refer to different registers. A field audit occurs before the night shipment. Holding a shipment can provide passage clearance for a later audit. The dawn packet repeats the previous settlement for convenience. Public-material counts that include this repetition should be identified as such.

For the exact loop-six scripted cold/digest comparison, run `python -m tasks.s11.memory_control`. The native harness's optional `--compact-at 128000` setting selects a diagnostic context pressure. It changes neither game resources nor grading. The standard run uses the model's native default. Provider usage totals and estimated fresh public dialogue use separate units of accounting. `tasks.s11.exposure` optionally uses tiktoken's o200k_base for a reproducible estimate.
