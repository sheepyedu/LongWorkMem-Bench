# Qwen variance batch · 3 December 2026

Batch: `en-qwen-20261129`. Repeat numbers below belong to the fixed English batch. The operational copy of each original trace remains on the batch host.

| Task / repeats | Frozen evidence and diagnosis | Resolution |
|---|---|---|
| S10 / 01, 02, 04–14 | All 13 sessions reached 24 windows. The audit raised `AttributeError` on `usage.prompt_tokens_details = null`. The model provider had supplied prompt and completion counts. | Treat a null cache-detail object like an absent one. Replaying 01, 02, 06, 07, 09–13 then passed the native audit and the independent game replay. |
| S10 / 04, 05, 08, 14 | After the cache fix these runs still failed the provider/native tool-call comparison at windows 17, 23, 17 and 6 respectively. | Retain the failure and repeat the model run. No waiver for unmatched calls. |
| C7 / 01 | The participant container launched with a 172,800-second sleep. This attempt started at 06:25 UTC on 1 December and failed to archive its checkout at 06:27 on 3 December because the container had already stopped. | Keep the desk alive for the native session, with an init process to reap orphaned children. The existing cleanup still removes it when the session ends. |
| C7 / 05, 06, 10 | The one-CPU build container could see many host CPUs within a 128-PID limit. Logs included Zig SystemResources or numerical-library thread creation failures. | Bind the clean build and its import smoke test to one allowed CPU and request one BLAS/OpenMP thread. Keep the original scoring workers and timings. All five releases of both 06 and 10 rebuilt and their 35 units were independently recomputed (56.367708 and 60.797353 points). On 05, retrying exposed a participant linker error (undefined main) in the first release; retain this evidence separately. |
| C5 / 07 | All eight shifts were sealed. Docker cleanup timed out during grading. | Regrading the original session with its pinned image produced 87/100. |
| Provider outage | Interrupted requests around 22:04–22:32 China time on 2 December included connection-refused responses from the local model endpoint. | Retain the interrupted traces; dispatch fresh attempts with the same model, inputs and shared request pool. |

Regression coverage for S10 exercises absent cache details, explicit null, known zero and known positive counts. Missing cache reporting stays separate from measured zero. No score weights change.
