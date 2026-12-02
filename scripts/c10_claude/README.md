# Native Claude Code on the C10 v3.1 workshop

Use the qualified C10 freeze and its author environment. The developer and observer Docker contexts need the pinned images. The driver needs Docker, the Claude CLI and the benchmark Python environment. Put the run and the native client's home outside the participant workstation. Use fresh directories per trial.

```sh
python -m scripts.c10_claude.participant run "$FREEZE" "$RUN" "$CLIENT_HOME"
python -m scripts.c10_claude.grade "$FREEZE" "$RUN"
python -m scripts.c10_claude.git_visibility "$RUN" "$FREEZE"
python -m scripts.c10_claude.recount "$RUN/grading"
python -m scripts.c10_claude.session_log "$RUN" "$REVIEW_DIR"
```

The standalone adapter uses the workspace's existing DeepSeek gateway. Set the provider key via the environment for its direct mode. The alternative operator-only transport uses the preconfigured SSH alias and remote credential helper. Both verify the returned provider model. The native CLI gets one workshop MCP shell, an isolated home, and the public orders. Scoring runs separately on the host after all five submissions have been frozen. The optional resume module restores this particular trial's between-shift migration using its archived public database, stage ledger and native client home.

The full trace is an operator artifact. It contains the model's prompts, replies, tool arguments and results. Restrict access to it. Publish only reviewed evidence. An original missing build due to host ENOSPC may be recovered for scoring from the exact sealed source and image. A failed or nondeterministic recovery requires investigation. Quota claims made by the participant have no effect on the grading driver.
