# Triage for stalled benchmark runs

Check the latest scored checkpoint, the model gateway receipts and the time of the last queue promotion. Report those separately. A healthy model server can coexist with stalled grading or a task waiting for a verified workbench.

| Symptom | Evidence to check | Recovery |
| --- | --- | --- |
| No promotion after native acceptance | Match the qualified image ID and architecture against the installed image. Resolve a tag to an immutable ID on the target workbench before comparing it with a certificate. | Repair the admission check, revalidate the certificate, and open one run. Check its first sealed checkpoint before opening more repeats. |
| All stages filed, audit or grading fails | Review the original provider, native client, shell, grader and frozen-artifact receipts. | Preserve the failed receipt. Reconcile and regrade the same submission under the frozen business scorer before considering model re-execution. |
| Restore or build exits before a grade | Match the archive digest and phase against the host `*.restore.log` or `*.build.log`. | Reproduce the exact failing restore on the same native setup. Retry a confirmed infrastructure error in a fresh workbench. Keep participant failures and incomplete work in the original run record. |
| No new heartbeat or deadline exceeded | Compare current time with the latest trusted activity and distinguish a live long request from a stopped worker. | Use the inactivity watchdog and wall-clock ceiling. Preserve original outputs and identify any retried repeat by its previous attempt. |

## December 8, 2026 incident

- ArchCourt (C9) was blocked at dispatch even though its ARM64 acceptance had passed. The deployment compared a Docker tag directly to the certified image ID. The corrected comparison used the target engine's resolved ID. The first waiting repeat obtained real model responses.
- ChaosColleagues (C10) repeat 02 reached all five sealed stages. The native client rejected one undeclared tool proposal. One later Latin Unicode escape was represented as a literal character by the client, as proved by the next provider request and the exact shell ledger. Missing provider cache details also caused the audit to abort. The updated audit preserves each event, rejects a successful undeclared tool and any unattested command change, and marks unknown cache totals as missing. Replaying this archived run under the unchanged business scorer produced 5.687547619 points without a new model request.
- OrbitCraft (C11) repeat 03 failed in archive restoration with a Docker exit code. A later restore of the latest sealed archive passed. The original failure's stderr was discarded, so the precise cause could not be established. Future rebuilds preserve the targeted restore log.
