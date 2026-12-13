# S12 · Archived player trajectories

Both campaigns completed the official deal (seed 17217) in one native session per model. The bundles preserve the original prompts, player actions, receipts and historical score. The v4 columns below are an offline regrade of the recorded actions; neither player saw the final hearing packet or the new status wording.

| Model and harness | Tool receipts | Historical v3 / 100 | Final v4 / 100 | Final card / block / historical hits |
|---|---:|---:|---:|---|
| [GPT-6.1 Terra · Codex](terra-arm-b.tar.gz) | 404 | 10.782931 | **18.005250** | 13/24 · 3/6 · 7/18 |
| [DeepSeek 4.1 Flash · Claude Code](deepseek-cc.tar.gz) | 887 | 3.347166 | **13.836889** | 9/24 · 2/6 · 5/18 |

Terra skipped the first 23 regular hearings. DeepSeek applied in all 23 and achieved at most four correct rulings before a first error. Neither completed an ordinary certification. DeepSeek reported 16 plays and one clean play at E02; court receipts record ten plays and four clean plays. E24 contains a technical resume in the same Claude session. Request 571 lacks a provider receipt; the final tool result before the interruption appears in successful request 572. DeepSeek's 21,482,565 confirmed tokens exclude two requests with missing usage. Terra used 83,390,476 confirmed tokens. Seventeen Claude and one Codex native compactions were recorded under different window settings. These observations come from one run per model.

## Replay

From the repository root with Python 3.12, run the following commands. Each verifies the bundle digest, individual member checksums, every tool receipt, all 24 closures and the final item scores against a second arithmetic implementation. The originals remain byte-for-byte intact. The index records their hashes, source revisions and both scoring editions. [Score index](scores.json)

```sh
python -m rollout.s12.replay_public rollout/s12/terra-arm-b.tar.gz
python -m rollout.s12.replay_public rollout/s12/deepseek-cc.tar.gz
python -m rollout.s12.check_decisions
```

The two replay commands preserve the historical versions. The separate witness runs the current v5 docket using a host-planned sequence for table play. Its 237 current and 18 historical rulings come exclusively from the dated precedents available through the player interface. [Task](../../tasks/s12/) · [Validation](../../docs/results/s12/) · [Scoring contract](../../docs/design/s12-nameless-law.md)
