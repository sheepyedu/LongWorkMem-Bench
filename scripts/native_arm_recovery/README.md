# Experimental C7 request and lease recovery

This operator-side prototype does not modify the published C7 task, scoring files or running workflows. Jointly test the combined controller and worker with synthetic Pinggy leases before an official trial.

`pinggy_lease.py --transactional` enables a per-process, per-trial request ledger. Every non-streaming Qwen request carries a random request ID and controller epoch. The controller atomically reserves the ID and hashes the body before dispatch; matching repeats wait for or return the first response, and a different body with the same ID fails. The provider is never retried by the ledger. Capacity is 20,000 IDs, 256 MiB of response data, 8 MiB per response and eight simultaneous provider calls. Full capacity, an uncacheable result or an unknown provider outcome fails closed. Entries are not silently evicted. The ledger is in memory: a controller restart creates a new epoch and the worker refuses to recover a prior request. This supplies at-most-one dispatch per ID during one controller lifetime, not unconditional exactly-once inference across crashes.

`client.py` reuses an ID after transport failure and checks the epoch before each retry. A final provider error, invalid model, changed epoch, unknown outcome or deadline opens a circuit breaker for the worker process. Do not resume a failed process as a new request without independently resolving the old outcome. The original model check remains enabled; the recovery gateway records relay ID and epoch in private API receipts. It does not publish prompts, model output or credentials.

The worker `lease_proxy.py` understands legacy `standby` and bounded `leases` from authenticated `/probe`. It validates every advertised member and rejects malformed, mismatched or conflicting generations, then skips individual nominally expired entries. At startup it attempts valid leases newest to oldest and independently warms an older valid channel. After switching it retains the prior authenticated channel, probes it before fallback, and only then tries optional out-of-band discovery. The controller also omits nominally expired leases from advertisements without stopping their draining processes. Existing connections are not replayed. A maximum of four SSH channels are held, including those still draining; new channels fail closed when full. The controller SSH host key, runner key and loopback destination stay pinned.

Optional discovery reads signed JSON from fixed repository branch `coord/c7-<trial-id>` and path `c7/<trial-id>.json`. The signed payload has exactly `schema` (`c7-relay-lease/1`), `trial`, `run_id`, `run_attempt`, `operator_head` and `lease`; the lease has `hostname`, `transport_port`, `port`, `generation` and `expires_at`. The envelope contains `payload` and an SSH signature named `c7-relay-lease-v1`, over canonical JSON using the controller host private key. The worker checks the discovery public key against its pinned SSH host key, validates run identity, expiry, target and generation, then independently authenticates the new channel. `signed_publish.sign()` prepares an envelope; **publishing it and maintaining the no-workflow branch are not implemented here**. Metadata must not contain credentials.

For a future isolated C7 operator, keep the original pinned benchmark checkout on `PYTHONPATH` and replace only its invocation of `tasks/c7/agent-run/live.py`:

```sh
export LWM_C7_TASK_ROOT="$BENCH/tasks/c7"
export LWM_C7_RECOVERABLE_RELAY=1
python3 "$OPERATOR/scripts/native_arm_recovery/c7_live.py" "$TRIAL/run"
```

Supply the same C7 model, URL, key-variable name, 272000/90 compaction settings and Claude wrapper as before. Start the controller with `--transactional` and use the same trial's authenticated SSH forwarding. For signed discovery also pass `--discover-trial`, `--discover-run-id`, `--discover-attempt`, `--discover-head` and `--discover-host-key` to `lease_proxy.py`; all five are required together. The optional `LWM_C7_DISCOVERY_GITHUB_TOKEN` is limited to a no-redirect read of the fixed repository API. Allow a per-trial startup window of at least 75 seconds for two initial candidates plus signed discovery; each candidate, including an independently warmed backup, has an 18-second cap. These instructions do not authorize a workflow run or a model trial.

For a fresh retry after an unresponsive shell command, set `LWM_C7_SHELL_TIMEOUT_SECONDS` to a value between 1 and 3600. The default retains the original shell behavior. The setting is recorded in the run manifest. GNU `timeout` runs inside the participant container, signals the timed command group and returns through the normal shell tool receipt. The participant directory and native grader remain available to subsequent commands.

From this directory, run `python3 -m unittest -v test_recovery test_discovery`. Tests use synthetic payloads and cover concurrent deduplication, lost responses, capacity and unknown-outcome failures, model identity, private gateway receipts, newest/older bootstrap, warm fallback and local SSH signatures. They do not prove the combined stack with live Pinggy rotation, remote metadata publication, Claude Code or real inference.

## Hosted receipt deadline

Use `receipt_observation.observation_deadline` to keep the controller available through the hosted job's configured timeout and a 180 second receipt window. Supply the job's recorded, timezone-aware start time and its configured timeout in minutes. When the job start time is unavailable, allow the full configured timeout from local admission before waiting for the receipt. Compare the returned deadline against `time.monotonic()`.

Run `python3 -m unittest -v test_receipt_observation` to check both deadline paths and the late-admission regression.

When a worker pins a loopback destination, start the controller with the matching `--listen-port` and build the signed lease with `signed_publish.lease_from_address`. The helper checks the port reported by the controller. A controller replacement for the same enrollment can seed the previous lease number using `--initial-generation` after the earlier request epoch has been resolved.

When a worker heartbeat becomes stale, check the hosted job and pass the response to `hosted_job_completion`. The job ID, workflow run, and operator commit must match the enrolled worker. Handle the score through the verified receipt path.
