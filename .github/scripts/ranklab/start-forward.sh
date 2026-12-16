#!/bin/bash
set -euo pipefail
umask 077
test "$(uname -m)" = aarch64
test "$(nproc)" -ge 4
case "${C7_TRIAL_ID:-}" in trial-01|trial-02|trial-03|trial-04) ;; *) exit 2;; esac
pin_file="$GITHUB_WORKSPACE/operator/.github/scripts/ranklab/$C7_TRIAL_ID.pub"
pin=$(< "$pin_file")
if [[ ! $pin =~ ^ssh-ed25519\ [A-Za-z0-9+/]{68}$ ]]; then
  printf '%s\n' 'Invalid canonical RankLab SSH host key' >&2
  exit 2
fi
ssh-keygen -l -f "$pin_file" >/dev/null
tmp="$RUNNER_TEMP/lwm-ranklab"
mkdir "$tmp"
python3 -m pip install --quiet --target "$tmp/deps" websockets==15.0.1
npm install --silent --prefix "$tmp/claude" @anthropic-ai/claude-code@2.1.341
"$tmp/claude/node_modules/.bin/claude" --version
ssh-keygen -q -t ed25519 -N '' -f "$tmp/runner.key"
python3 - "$tmp" <<'PY'
import json
import os
from pathlib import Path
import sys
tmp = Path(sys.argv[1])
trial = os.environ["C7_TRIAL_ID"]
if trial not in {"trial-01", "trial-02", "trial-03", "trial-04"}: raise ValueError("Unsupported C7 retry identity")
receipt = {"trial": trial, "commit": os.environ["RANKLAB_OPERATOR_COMMIT"],
           "run_id": int(os.environ["GITHUB_RUN_ID"]),
           "run_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
           "runner_key": (tmp/"runner.key.pub").read_text().split()[:2]}
(tmp/"enrollment.json").write_text(json.dumps(receipt) + "\n")
PY
