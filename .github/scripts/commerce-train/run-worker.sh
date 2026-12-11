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
printf 'c10-controller %s\n' "$(cut -d' ' -f1,2 "$support/host.pub")" > "$tmp/known-hosts"
stage=relay_auth
ready=
for _ in $(seq 1 30); do
  python3 "$support/lease_proxy.py" --address "$support/address.json" \
    --key "$tmp/runner.key" --known-hosts "$tmp/known-hosts" \
    --host-key-alias c10-controller --listen-port 18780 >>"$tmp/ssh.log" 2>&1 &
  candidate=$!
  for _ in $(seq 1 14); do
    if ! kill -0 "$candidate" 2>/dev/null; then break; fi
    if curl --noproxy '*' --fail --silent --max-time 4 http://127.0.0.1:18780/probe >/dev/null; then
      ready=1
      break
    fi
    sleep 1
  done
  if test "$ready" = 1; then break; fi
  kill -TERM "$candidate" 2>/dev/null || true
  wait "$candidate" 2>/dev/null || true
  sleep 5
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
