# S10 · Apex Draft 3.2

[Task, Docker build and run commands](../../tasks/s10/) · [Per-seed scripted calibration](calibration.json)

The official tournament uses seed **41073**. The calibration runs the host policies on 30 development seeds (41073–41102). For each seed, the three coaches take over the same game state at the start of Game 3. Scores include the shared first two games.

| Scripted coach at the finals | Mean tournament score / 100 |
|---|---:|
| Continuous history | 67.96 |
| Summary handover | 68.78 |
| Cold takeover | 50.56 |

The release has no published native-model rollout for edition 3.2. New native runs write their manifests, prompts and tool receipts under `rollout/s10/edition3.2/<run-name>/`. The task README includes the replay and audit commands for each harness.
