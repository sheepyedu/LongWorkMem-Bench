#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/commerce-train"
tmp="$RUNNER_TEMP/lwm-c10"
export PATH="$tmp/claude/node_modules/.bin:$PATH"
export PYTHONPATH="$tmp/deps"
stage=relay_config
finish() {
  rc=$?
  trap - EXIT
  python3 "$support/public-receipt.py" "$tmp" "$stage"
  if test -s "$tmp/receipt.json"; then
    if ! curl --noproxy '*' --fail --silent --max-time 15 \
      --header 'Content-Type: application/json' --data-binary "@$tmp/receipt.json" \
      http://127.0.0.1:18780/result >/dev/null; then
      echo 'Receipt retained as a workflow artifact'
    fi
  fi
  exit "$rc"
}
trap finish EXIT
readarray -t endpoint < <(python3 "$support/public-receipt.py" --endpoint "$support/address.json")
test "${#endpoint[@]}" = 3
host="${endpoint[0]}"
port="${endpoint[1]}"
if test "${endpoint[2]}" = websocket; then
  transport_args=(-o "ProxyCommand=python3 $support/arm64-ssh-relay.py client $host")
else
  transport_args=(-p "${endpoint[2]}")
fi
printf 'c10-controller %s\n' "$(cut -d' ' -f1,2 "$support/host.pub")" > "$tmp/known-hosts"
stage=relay_auth
ready=
for _ in $(seq 1 40); do
  if ssh -F /dev/null -C -f -N -i "$tmp/runner.key" \
      "${transport_args[@]}" \
      -o "UserKnownHostsFile=$tmp/known-hosts" -o GlobalKnownHostsFile=/dev/null \
      -o HostKeyAlias=c10-controller -o StrictHostKeyChecking=yes \
      -o BatchMode=yes -o IdentitiesOnly=yes -o IdentityAgent=none \
      -o ConnectTimeout=18 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 \
      -o ExitOnForwardFailure=yes -L "127.0.0.1:18780:127.0.0.1:$port" \
      benchmark@"$host" >>"$tmp/ssh.log" 2>&1; then
    ready=1
    break
  fi
  sleep 8
done
test "$ready" = 1
stage=relay_probe
curl --noproxy '*' --fail --silent --retry 2 --retry-connrefused --max-time 20 http://127.0.0.1:18780/probe >/dev/null
echo 'Pinned authenticated relay probe passed'
export C10_API_KEY=authenticated-loopback
export DOCKER_CONTEXT=default
stage=trial
python3 "$support/trial.py" --repo "$GITHUB_WORKSPACE/bench" \
  --freeze "$tmp/frozen/freeze.json" --trial "$tmp/trial" --model qwen4-35b-a3b --url http://127.0.0.1:18780/v1/chat/completions
