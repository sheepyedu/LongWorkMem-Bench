#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/commerce-train"
tmp="$RUNNER_TEMP/lwm-c10"
export PATH="$tmp/claude/node_modules/.bin:$PATH"
export PYTHONPATH="$tmp/deps"
host="$(python3 -c 'import json,re,sys; x=json.load(open(sys.argv[1]))["hostname"]; assert re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)*[.]lhr[.]life",x); print(x)' "$support/address.json")"
port="$(python3 -c 'import json,sys; x=json.load(open(sys.argv[1]))["port"]; assert type(x) is int and 1024<x<65536; print(x)' "$support/address.json")"
printf 'c10-controller %s\n' "$(cut -d' ' -f1,2 "$support/host.pub")" > "$tmp/known-hosts"
ready=
for _ in $(seq 1 48); do
  if ssh -f -N -i "$tmp/runner.key" \
      -o "ProxyCommand=python3 $support/arm64-ssh-relay.py client $host" \
      -o "UserKnownHostsFile=$tmp/known-hosts" -o HostKeyAlias=c10-controller \
      -o StrictHostKeyChecking=yes -o BatchMode=yes -o IdentitiesOnly=yes \
      -o ConnectTimeout=18 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 \
      -o ExitOnForwardFailure=yes -L "127.0.0.1:18780:127.0.0.1:$port" \
      benchmark@"$host" >>"$tmp/ssh.log" 2>&1; then
    ready=1
    break
  fi
  sleep 10
done
test "$ready" = 1
curl --noproxy '*' --fail --silent --max-time 8 http://127.0.0.1:18780/probe >/dev/null
export C10_API_KEY=authenticated-loopback
export DOCKER_CONTEXT=default
rc=0
python3 "$support/trial.py" --repo "$GITHUB_WORKSPACE/bench" \
  --freeze "$tmp/frozen/freeze.json" --trial "$tmp/trial" --model qwen4-35b-a3b --url http://127.0.0.1:18780/v1/chat/completions || rc=$?
python3 - "$tmp" <<'PY'
import json
from pathlib import Path
import sys
root = Path(sys.argv[1])
result = json.loads((root/"trial/result.json").read_text())
result["trial"] = "trial-01"
(root/"receipt.json").write_text(json.dumps(result) + "\n")
print("C10 outcome", result["status"], "stage", result["stage_code"])
PY
curl --noproxy '*' --fail --silent --max-time 30 \
  --header 'Content-Type: application/json' --data-binary "@$tmp/receipt.json" \
  http://127.0.0.1:18780/result >/dev/null
exit "$rc"
