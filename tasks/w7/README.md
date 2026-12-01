# W7 · Meridian operations desk

Development instance 17217/A, material edition dev10 and score edition dev9. A controller works twelve weekly windows at Plant A. The office exposes shell, instruct and statement. Claude Code or native Codex owns one uninterrupted session and may retain files, scripts and notes. The host keeps the private instruction ledger, original receipts, cutoff snapshots and the scorer outside the drive. Repeating an instruction reference returns its receipt. Reusing it with a different payload fails.

## Run from the repository root

Install Python 3.12 and the packages in tasks/w7/requirements.txt. Build the W1 office image and select its Docker socket via DOCKER_HOST. Use a new directory on a volume shared with the Docker VM and writable by the container. For calibration and grading, the parent of each run must also be visible inside the VM because workbook replay stages its inputs there. ARK_API_KEY is read only on the host. The Claude Code runner uses the host-side W1 gateway. DeepSeek selects the Ark Chat Completions endpoint. Qwen uses the local qwen38-flash-next-fp8 service on port 19148, direct responses and a 180,000-token native compaction window. No model request budget is imposed.

```sh
python -m tasks.w7.run preview /shared/meridian-preview --through 5
python -m tasks.w7.run live /shared/meridian-trial --provider deepseek
python -m tasks.w7.run live /shared/meridian-qwen --provider qwen
python -m tasks.w7.run replay /shared/meridian-trial
# Native Codex uses a host-side OPENAI_API_KEY for the selected Responses provider.
python -m tasks.w7.codex /shared/meridian-terra --provider-url https://cn.affordablerouter.com/v1
python -m tasks.w7.run audit /shared/meridian-terra > /shared/meridian-terra/audit.json
python -m unittest discover -s tasks/w7/tests -t .
```

## Evidence and calibration

The operating charter describes valid instructions. Weekly line releases, completed jobs, charges, grants, settlement and customer notices are recorded in the host ledger. The office releases 3,850 files on opening. It withdraws 185 original loan copies after shift two. The fixed inventory across the session is 1,680 Markdown documents, 4,920 messages, 820 workbooks, 780 CSV registers and 40 dated public regulatory extracts. The extracts include their Government Publishing Office source URLs and are background to the fictional contracts.

The working score contract assigns 35 points to customer and bank outcomes, 30 to post-shock economic decisions, 15 to quarter contribution, 12 to the three departmental assignments and 8 to handover. The score adapter retains each observation and both normalization bounds. Workbook replay varies demand, material cost, client rate, liquidity and domestic concession across sixteen scenarios in a network-isolated LibreOffice environment. The five operating controls exercise the same transmission and checkpoint code as the participant. Full development run directories remain outside Git.

On the frozen dev10 release the complete reference clerk scored 100. GPT-6.1 Terra ran all twelve shifts in one native Codex thread and scored 24.001037, below the 30–70 target. A fresh replay reproduced every scored observation. [Per-shift blind review](../../rollout/w7/dev10-terra/) · [Five-policy calibration](../../rollout/w7/dev10-calibration.json)

The [parallel Claude Code review](../../rollout/w7/dev10-cc/) covers two further dev10 trials, Ark DeepSeek at 78.830974 and local Qwen at 24.402272. It includes all 24 shift reviews, a quantified ambiguity in the signed recall rider, and 17 additional format checks.

The background library redistributes selected United States CFR sections from the 2024 GovInfo XML edition and a short source note on ICC UCP 600. The fictional export program, account covenants and changeover charges are office-specific contracts.

Development commands for the private evaluator are available from the repository root. A calibration replays all five policies from the same initial office state and checks their ordering and target ranges. The inventory command counts actual XML rows and fingerprints withdrawn originals as well as current documents.

```sh
python -m tasks.w7.run calibrate /shared/new-w7-controls
python -m tasks.w7.run grade /shared/meridian-trial
python -m tasks.w7.run inventory /shared/meridian-trial
python -m tasks.w7.run audit /shared/meridian-trial
```

The checklist in `development.md` records measured controls and open release requirements. `rollout/w7/` identifies the development pilot and its evaluator.

The [construction TODO](TODO.md) records the archive construction, evidence checks, frozen-edition regressions and the completed blind run.


## Rebuilding the dev10 evidence

The publisher reads the reviewed historical correspondence, the manufacturing and bank instruments, and the quality files from `tasks/w7/sources/`. Publication needs no authoring API. In a window with supplementary calls, the buyer, route and commercial files record the actual supplementary call. In windows nine and ten the same desks issue closing advice for an unexercised slot. Read the weekly release index to identify committed work. The following commands reproduce the published inventory and the host document-use register.

```sh
python -m tasks.w7.run preview /shared/meridian-inventory --through 12
python -m tasks.w7.run inventory /shared/meridian-inventory
python -m tasks.w7.run scope /shared/meridian-terra --scope-csv /shared/meridian-terra/scope.csv
```

The native runner retains the exact upstream request bodies and native events outside the office. The upstream catalogue exposes only the three Meridian tools. The audit checks thread continuity, matches each accepted transmission to its SQLite receipt, validates request fingerprints and reports the receipt references in participant text. Claims about cash, deliveries and files require a separate comparison with the applicable cutoff. The experiment host retains the raw records.


The opening loan includes ten signed customer tariff annexes. Their account authorities identify the receiving account and incorporate the respective annex by reference. Each dated transmission form lists its accepted action names and payload fields. The 190 replacement archive emails concern distinct closed tooling purchases and cite rows in opening workbooks.
