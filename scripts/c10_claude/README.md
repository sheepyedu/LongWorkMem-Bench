# Native Claude Code on the C10 v3.2 workshop

Use the qualified C10 freeze and its author environment. The developer and observer Docker contexts need the pinned images. The driver needs Docker, the Claude CLI and the benchmark Python environment. Put the run and the native client's home outside the participant workstation. Use fresh directories per trial.

```sh
python -m scripts.c10_claude.participant run "$FREEZE" "$RUN" "$CLIENT_HOME"
python -m scripts.c10_claude.grade "$FREEZE" "$RUN"
python -m scripts.c10_claude.git_visibility "$RUN" "$FREEZE"
python -m scripts.c10_claude.recount "$RUN/grading"
python -m scripts.c10_claude.session_log "$RUN" "$REVIEW_DIR"
```

The standalone adapter uses the workspace's existing DeepSeek gateway. Set the provider key via the environment for its direct mode. The alternative operator-only transport uses the preconfigured SSH alias and remote credential helper. Both verify the returned provider model. The native CLI gets one workshop MCP shell, an isolated home, and the public orders. Scoring runs separately on the host after all five submissions have been frozen. The optional resume module can restore the archived public database at a verified between-shift boundary using the original stage ledger and native client home. The release archive restores issued Git prerequisites during normal delivery.

For a Qwen OpenAI-compatible chat endpoint, set `LWM_C10_PROVIDER=qwen`, `LWM_C10_MODEL` to the exact response model ID and `LWM_C10_CHAT_URL` to the complete chat-completions URL. The key is read from `OPENAI_API_KEY`, or from the environment variable named by `LWM_C10_KEY_ENV`. The URL must not contain credentials, a query or fragment. Qwen mode disables thinking and sets the native compaction window to 272000 with a 90 percent threshold; the 16384 output allowance stays unchanged. Retain these settings for resume, which rejects a mismatch with the saved run. For grading and auditing, set `LWM_C10_MODEL` to the same expected model ID; the audit checks the manifest, each request and each response against it. Without custom settings the original DeepSeek behavior remains in effect.

The full trace is an operator artifact. It contains the model's prompts, replies, tool arguments and results. Restrict access to it. Publish only reviewed evidence. Storage readiness failures stop qualification or handover and preserve a sealed source receipt when a snapshot exists. The v3.1 disk-recovery replay is archived at commit d0db2294. Quota claims made by the participant have no effect on the grading driver.
