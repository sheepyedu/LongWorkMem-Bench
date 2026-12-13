# Benchmark batch execution timeouts

The variance runner accepts an optional wall-clock limit per execution. It includes startup, interaction, tool calls, and scoring. It does not impose a model request quota. A timed-out execution retains its files and logs. Its status is `failed` with `failureKind=timeout` and a null score. The worker slot then starts its next queued execution. If a worker remains in an uninterruptible kernel wait after termination signals, the portable runner records `wall_clock_cleanup_pending` for operator follow-up. A timeout with no provider call does not qualify for automatic setup-failure replay.

```sh
python -m scripts.variance_batch run /path/to/batch --max-run-seconds 108000
```

For an external dispatcher, use `DeadlinePolicy` with the dispatch timestamp and the latest real trace, tool, or checkpoint activity. During grading, keep the wall-clock deadline and disable the idle deadline when the verifier provides no heartbeat. Record the timeout before signaling the verified run process tree. Keep the terminal classification with the same run ID, release its dispatch slot only after the worker exits, and retain any independently verified score that was committed before termination.

## December 5 Qwen batch incident

- W11 remained in flight for nearly 47 hours despite issuing model requests. The 30-hour wall-clock deadline closed the stalled attempt and retained its partial trajectory.
- The deployment also checks for 45 minutes of inactivity during interaction. A previous successful C12 execution took about 27 hours, so the batch-wide wall-clock limit was set to 30 hours. This is an operating limit for that batch.
- C12 received a shell tool call without the declared `command` field. Its handler raised an exception and gave the controller no reply. Invalid arguments now return a recoverable MCP tool error.
- W15 delivered all 11 rounds, then the score adapter passed the freeze pathname where the audit helper expected a parsed object. The audit helper now accepts a file path as well as an already loaded gate. Host and isolated replay agreed on the existing run, so recovery required no new model requests.
- C7 resumed dispatch after a stuck Docker command. Some repeated attempts did not supply the required `build.sh`. The clean-build failures and sealed sources were retained with no computed score.
- The ARM64 tickets for C9, C10, C11, and S13 also depended on a removed local Docker workstation. Queue timeout handling cannot replace the original images or calibration. Resume these seats after validating the released workstations and hardware-specific gates.
