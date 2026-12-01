# Crossport 5.2 · Claude Code desk

Run one continuous nine-release session. Each morning the participant ships a dispatcher against the current 112–496 booking portfolio. The ports draw on different signed histories. Each seals its charter before the same four forecasts. The browser, traffic, eight daily instruments and customer feedback follow edition 5.1. Two opening documents changed for 5.2 to remove the score allocation and aggregation. The public desk retains the forecast probabilities, contractual obligations and business objective.

Only the offline participant desk is mounted by its shell. The tools, provider credentials, host reference, alternative port history and evaluation evidence stay on the experiment host. The runner checks the opening tree's fingerprint, restricts the native tool catalogue and checks outbound requests for known private signatures. Each handoff freezes the deployed site before customer settlement. Full provider requests, native events, shell results and closing records are private host artifacts.

Use the C4 Docker image, native Claude Code, a Docker-shared absolute parent and fresh destination names. For DeepSeek configure the host's `ARK_API_KEY`. For local Qwen the runner uses the OpenAI-compatible service at loopback port 19148. The two commands can run concurrently under separate session IDs.

```sh
python -m tasks.c4.preflight /shared/c4/preflight --edition 5.2
python -m tasks.c4.v5.reference /shared/c4/reference reference --edition 5.2
python -m tasks.c4.v5.reference /shared/c4/starter starter --edition 5.2
python -m tasks.c4.run /shared/c4/deepseek --edition 5.2 --model deepseek
python -m tasks.c4.run /shared/c4/qwen --edition 5.2 --model qwen
```

The archived local Qwen session reached its service context ceiling during R1 with the native default configuration. The continuation restores the same session transcript and workspace into a fresh directory, verifies the identical opening ticket, and preserves the interrupted invocation and all previous provider calls. For this recorded failure the first resumed release uses a 16,384-token output allowance so the native summarizer can fit. Subsequent releases use the normal output allowance. For fresh trials with a deliberately matched compaction setting, both seats accept `--compact-window 180000` through `tasks.c4.v52.claude`.

```sh
python -m tasks.c4.v52.claude /shared/c4/qwen-continued --model qwen --resume-from /shared/c4/qwen --compact-window 180000
```

Scoring 5.0 reproduces the enrolled measure, including the original first-booking player probe. Review 5.1 reopens each dated browser against its original signed orders and charter, verifies that it publishes the same full receipt, and plays each correctly reported, physically admitted voyage at its scheduled arrival. The customer selects the booking through its option and checks the destination one slot before arrival and at arrival. Incorrect or absent arrivals and surplus arrival IDs reduce the arrival component. The other six groups and the physical close come from the frozen receipt. Both measures can be reproduced on a full material 5.1 or 5.2 session with saved customer deliveries.

```sh
python -m tasks.c4.grade /shared/c4/deepseek /shared/c4/deepseek-original --scoring 5.0
python -m tasks.c4.grade /shared/c4/deepseek /shared/c4/deepseek-reviewed --scoring 5.1
python -m tasks.c4.v52.audit /shared/c4/deepseek /shared/c4/deepseek-inspection
python -m tasks.c4.v52.formats /shared/c4/reference /shared/c4/format-review
python -m tasks.c4.v52.coverage /shared/c4/coverage.json /shared/c4/reference /shared/c4/deepseek /shared/c4/qwen
python -m tasks.c4.v5.paired /shared/c4/pairs.json /shared/c4/reference /shared/c4/reference /shared/c4/deepseek /shared/c4/qwen
```

The operation audit links each shell call to its native call ID, returned bytes and provider exchange. It verifies every issued prompt, packet, source tree, signed receipt and independent replay. The full reading files include the participant's commands, results and handoffs. Only sanitized summaries and fingerprints belong in Git. The archival exposure check accepts the 5.0/5.1 batch directory and a new JSON filename with `--legacy-exposure`. [Rollout and findings](../../../rollout/c4/)
