# W16 · FedProcure

The [twelve-release edition](long/) extends the five-lot procurement with contested proposal versions, binding commercial elections, a scope amendment, and partial corrective re-award. The build below recreates the original five-release edition.

An English five-release procurement and bid-protest benchmark. The officer evaluates a coupled modernization solicitation covering civil work, equipment, SCADA, independent verification and five-year service. Source-selection decisions change the attainable price frontier and the agency's later protest record.

The [participant operating contract](public/TASK.md) describes the dated filing windows and authorized operations. The [source lock](sources/source-lock.json) pins 38 federal regulatory sections, 21 GAO decisions and 1,279 USAspending award observations. Ten decision bodies come from official GovInfo PDFs. Eleven headnotes are tied to captures of the official GAO decisions. The comparative awards retain their reported amounts, identifiers, dates, descriptions and agencies. RGTMA, the live bidders and their communications are exercise records.

The final builder generates 2,205 documentary objects, including 35 inquiry exhibits. An acceptance seal binds the source-derived case inventory, scoring and office code, exact native client binaries and image identity. Keep the source bundle, case root, evaluation files and credentials in the trusted controller. Only the released folders and a working directory are mounted in the networkless workbench.

## Build and checks

Use a system-disk worktree from the repository root and Python with ``openpyxl`` and ``tiktoken``. The Docker runtime inherits the project's ``omnitax-w10-seat:1`` image. Its build context includes read-only copies of the Python ``openpyxl`` and ``et_xmlfile`` packages and the host's ripgrep executable. The office runs on the host. The participant processes have no networking, run as UID 65534, and start with no-new-privileges.

```bash
mkdir -p runs/w16/image-context/packages
cp tasks/w16/Dockerfile runs/w16/image-context/
python3 - <<'PY'
import importlib
from pathlib import Path
import shutil

for name in ("openpyxl", "et_xmlfile"):
    package = Path(importlib.import_module(name).__file__).parent
    shutil.copytree(package, Path("runs/w16/image-context/packages") / name,
                    dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
PY
cp -L "$(command -v rg)" runs/w16/image-context/rg
docker build --network none -t fedprocure-w16-seat:1 runs/w16/image-context
python3 -m tasks.w16.materials runs/w16/case
W16_CASE="$PWD/runs/w16/case" python3 -m unittest discover -s tasks/w16/tests -v
python3 -m tasks.w16.controls runs/w16/case runs/w16/controls
```

The scripted controls include an omission, indiscriminate exclusion, lowest-lot-price selection, static price-book evaluation, a round-local documentary control and two deterministic policy proxies. The reference follows the full legal and financial process. The proxies are labeled controls. Actual model behavior and usage come from the native runs.

Run ``tasks.w16.preflight`` once for each family in each mode, using the same executables and Terra model catalogue as the real runs. Its local response fixture uses no provider requests and drives the five actual native filing turns. It checks the different session retention modes, the protected host boundary, provenance of received records, inquiry retry behavior and submission receipts. Give the four fixture directories and scripted controls to ``tasks.w16.acceptance``.

```bash
python3 -m tasks.w16.preflight codex runs/w16/case "$W16_CODEX" runs/w16/offline-codex-continuous \
  --catalog "$W16_TERRA_CATALOG" --mode continuous
python3 -m tasks.w16.preflight codex runs/w16/case "$W16_CODEX" runs/w16/offline-codex-reset \
  --catalog "$W16_TERRA_CATALOG" --mode reset
python3 -m tasks.w16.preflight claude runs/w16/case "$W16_CLAUDE" runs/w16/offline-claude-continuous --mode continuous
python3 -m tasks.w16.preflight claude runs/w16/case "$W16_CLAUDE" runs/w16/offline-claude-reset --mode reset
python3 -m tasks.w16.acceptance runs/w16/case runs/w16/controls runs/w16/acceptance.json runs/w16/acceptance-checks \
  runs/w16/offline-codex-continuous runs/w16/offline-codex-reset \
  runs/w16/offline-claude-continuous runs/w16/offline-claude-reset
```

## Native runs and replay

Keep credentials in the trusted host environment or supply them through the campaign's private controller input. The two configured destinations are the AffordableRouter OpenAI-compatible endpoint for GPT-6.1 Terra high and Ark for DeepSeek 4.1 Flash. See ``tasks.w16.campaign --help`` for the four-condition run. A repeatable ``--condition`` selects seats for a regression rerun from the same fully accepted suite. The controller allows each case to finish and records actual input and output tokens, including the subset of input served from cache.

For a transport interruption, invoke ``tasks.w16.native --resume-incomplete`` with the interrupted output directory and the same case, native client, catalogue, session mode and acceptance seal. The accepted rounds, workspace and saved native session remain in force. Verify the path with ``tasks.w16.preflight --exercise-restart``, which reproduces an interruption without sending provider requests.

To replay a recorded run, use the sealed case and the preserved ``journal.jsonl``. The score is reconstructed from the journal. The audit inspects every retained native event and provider frame along with workbench calls, receipts and filed references. Detailed model assertions and anomalies are available for human review in the host audit.

```bash
python3 -m tasks.w16.score runs/w16/case runs/w16/live/codex-continuous
python3 -m tasks.w16.audit runs/w16/case runs/w16/live/codex-continuous
```
