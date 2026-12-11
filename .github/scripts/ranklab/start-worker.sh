#!/bin/bash
set -euo pipefail
umask 077
test "$(uname -m)" = aarch64
test "$(nproc)" -ge 4
support="$GITHUB_WORKSPACE/operator/.github/scripts/ranklab"
tmp="$RUNNER_TEMP/lwm-ranklab"
mkdir "$tmp"
python3 -m pip install --quiet --target "$tmp/deps" websockets==15.0.1 cryptography==46.0.3
npm install --silent --prefix "$tmp/claude" @anthropic-ai/claude-code@2.1.341
"$tmp/claude/node_modules/.bin/claude" --version
curl --fail --location --retry 2 -o "$tmp/cloudflared" \
  https://github.com/cloudflare/cloudflared/releases/download/2026.12.0/cloudflared-linux-arm64
printf '%s  %s\n' 113022beb797eb4bb1fa4a32f451aac7ea013dbfad1a55ee22b59c424bf2d373 \
  "$tmp/cloudflared" | sha256sum -c -
chmod 700 "$tmp/cloudflared"
ssh-keygen -q -t ed25519 -N '' -f "$tmp/runner.key"
export PYTHONPATH="$tmp/deps"
session="$GITHUB_RUN_ID:$GITHUB_RUN_ATTEMPT:$GITHUB_JOB"
nohup python3 -u "$support/arm64-reverse-rendezvous.py" --timeout 20900 \
  --controller-public-key "$support/controller.pub" --session "$session" \
  >"$tmp/rendezvous.json" 2>"$tmp/rendezvous.log" </dev/null &
for _ in $(seq 1 30); do
  if test -s "$tmp/rendezvous.json"; then break; fi
  sleep 1
done
ws_port="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ws_port"])' "$tmp/rendezvous.json")"
nohup "$tmp/cloudflared" tunnel --no-autoupdate --protocol http2 \
  --url "http://127.0.0.1:$ws_port" >"$tmp/tunnel.log" 2>&1 </dev/null &
python3 "$support/enrollment.py" "$tmp" "$session"
