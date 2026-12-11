#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/ranklab"
tmp="$RUNNER_TEMP/lwm-ranklab"
export PATH="$tmp/claude/node_modules/.bin:$PATH"
ssh_port="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ssh_port"])' "$tmp/rendezvous.json")"
printf 'ranklab-controller %s\n' "$(cut -d' ' -f1,2 "$support/host.pub")" > "$tmp/known-hosts"
ssh -f -N -i "$tmp/runner.key" -p "$ssh_port" \
  -o "UserKnownHostsFile=$tmp/known-hosts" -o HostKeyAlias=ranklab-controller \
  -o StrictHostKeyChecking=yes -o BatchMode=yes -o IdentitiesOnly=yes \
  -o ConnectTimeout=600 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 \
  -o ExitOnForwardFailure=yes -L 127.0.0.1:18780:127.0.0.1:18881 \
  benchmark@127.0.0.1 >>"$tmp/ssh.log" 2>&1
curl --noproxy '*' --fail --silent --max-time 8 http://127.0.0.1:18780/probe >/dev/null
export C7_API_KEY=authenticated-loopback
rc=0
python3 "$support/trial.py" --repo "$GITHUB_WORKSPACE/bench" \
  --trial "$tmp/trial" --model qwen4-35b-a3b --url http://127.0.0.1:18780/v1/chat/completions || rc=$?
python3 - "$tmp" <<'PY'
import json
from pathlib import Path
import sys
root = Path(sys.argv[1])
result = json.loads((root/"trial/result.json").read_text())
result["trial"] = "trial-01"
(root/"receipt.json").write_text(json.dumps(result) + "\n")
print("RankLab outcome", result["status"], "stage", result["stage_code"])
PY
curl --noproxy '*' --fail --silent --max-time 30 \
  --header 'Content-Type: application/json' --data-binary "@$tmp/receipt.json" \
  http://127.0.0.1:18780/result >/dev/null
exit "$rc"
