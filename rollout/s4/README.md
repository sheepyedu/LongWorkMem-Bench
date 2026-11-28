# S4 rollouts

[DeepSeek 4.1 Flash evidence](deepseek-v4.1-flash/english-repeat/) includes the grade, usage, request counts, replay material and checksums. From the repository root, with the [task dependencies](../../tasks/s4/) installed, run

```sh
python scripts/replay_language_trial.py s4 rollout/s4/deepseek-v4.1-flash/english-repeat
```

[GPT-6.1-terra evidence](gpt61terra-codex/) includes the Codex game and its grade. Extract its replay archive and use the [S4 native replay command](../../tasks/s4/).
