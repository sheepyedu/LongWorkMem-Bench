 ____  ______        __
|  _ \/ ___\ \      / /
| | | \___ \\ \ /\ / / 
| |_| |___) |\ V  V /  
|____/|____/  \_/\_/   
                       

Welcome to PAI DSW!

Default python environment: (files in site_packages_path will be committed in image)
╭────────────────────────┬─────────────────────────────────────────┬───────────────────╮
│ path                   │ site_packages_path                      │ commit_to_image   │
├────────────────────────┼─────────────────────────────────────────┼───────────────────┤
│ /usr/local/bin/python3 │ /usr/local/lib/python3.11/site-packages │ yes               │
╰────────────────────────┴─────────────────────────────────────────┴───────────────────╯

Mounted datasets: (mount_path is where you could access dataset in dsw instance, files in mount_path will not be committed in image)
╭────────┬───────────┬────────────────┬────────────────────────────────────────┬───────────────────╮
│ type   │ name      │ mount_path     │ dataset_info                           │ commit_to_image   │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ BMCPFS │ workspace │ /mnt/workspace │ cpfs-03001u70faecthn4bkib9:/           │ no                │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ BMCPFS │           │ /mnt/data/     │ cpfs-03001u70faecthn4bkib9:/           │ no                │
├────────┼───────────┼────────────────┼────────────────────────────────────────┼───────────────────┤
│ OSS    │           │ /mnt/oss/      │ oss://ai-pai-jyy-beijing-oss/skillRSI/ │ no                │
╰────────┴───────────┴────────────────┴────────────────────────────────────────┴───────────────────╯

Hint: 使用内置的 pai-dsw connect 命令可进入到运行中 DLC 任务的 Pod 内，用于问题排查，Agent 内可以结合 /pai-dsw-connect skill 使用。

# C9 native trial preparation

The workflow pins the author-validation code from #68 and qualifies the published edition on each native ARM64 worker before issuing that worker's runner key. Each worker performs the original controls before opening its model session.

`trial.py mark` records the machine boot ID and the paths and digest of the newly produced `acceptance.json`; `trial.py run` verifies the record and then runs the original `verify_certificate` on the same host. The runner uses the original `c9-archcourt-v1.1` checkout and release archive. It creates an external overlay with the two exact reviewed #61 adapter scripts and the pinned main gateway; all `tasks/c9` modules resolve to the original task tree. The original scorer and certificate generation remain untouched. The published edition and current campaign are joined only through a separate symlink view.

The #61 adapter runs one Claude Code 2.1.341 session for model `qwen4-35b-a3b` with 272000/90 native compaction. The loopback endpoint is reached over the authenticated pinned SSH lease proxy. A successful result requires the original score, verified improvement, #61 trace audit, certificate re-verification and five native context assertions. `private-receipt.json` carries the bounded total only over the pinned SSH route; the public `receipt.json` omits the total and contains no task input or model output.

The exact host and Docker identity must remain the same from qualification through scoring. A GitHub-hosted job has a 360-minute cap; the time needed for admission plus all five shifts and grading is not yet proven to fit. The scoped Docker wrapper retains each original sealed image ID under a second local tag when a rebuild moves the canonical tag. On a job timeout or forced cancellation, an `always()` artifact step may not run; no raw task or trace artifact is uploaded as a fallback.

The workflow assigns one of `trial-01`, `trial-02`, `trial-03` or `trial-04` to each worker. Each dispatch uses its own worker, key, enrollment artifact, score receipt and relay. After the enrollment artifact is uploaded, `rendezvous.py` polls only `c9/<trial-id>.json` on that trial's separate `coord/c9-<trial-id>` branch in the fixed repository. The controller publishes `schema`, `trial`, `run_id`, `run_attempt`, `operator_head`, `host_key` and a `lease` containing `hostname`, `transport`, `transport_port`, `port`, `generation` and `expires_at`. The first five identity fields must match this run exactly, the host key must be a valid SSH Ed25519 public key, and the lease must be an unexpired allowed Pinggy TCP endpoint. Metadata for any other trial is rejected even if the run and commit fields match. Only after validation are the public key and address written into the private runner directory for the SSH lease proxy. The repository file must never contain model credentials. The optional GitHub token is used only for the fixed API endpoint, redirects are forbidden, and the token is removed before the trial process starts.

Provision a controller and separate coordination branch for each selected trial. For each run, verify the uploaded enrollment artifact's trial, run ID, attempt, operator commit and ephemeral public key, then publish its matching rendezvous metadata. The CPU relay must validate that same trial ID in `/result`. Reserve a slot under the operator's concurrency limit before enrolling a worker that has qualified.

Local checks: `python3 -m unittest -v test_trial test_rendezvous`, `bash -n run-trial.sh`. They exercise overlay source identity, MCP initialization, boot/certificate marker mismatch, run-bound rendezvous and key validation, loopback URL validation and public/private receipt separation; they do not constitute full native qualification or a live model run.
