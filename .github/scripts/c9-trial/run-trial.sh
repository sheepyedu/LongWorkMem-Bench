#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/c9-trial"
tmp="$RUNNER_TEMP/c9-trial"
trial_id="${C9_TRIAL_ID:-trial-01}"
case "$trial_id" in trial-01|trial-02|trial-03|trial-04) ;; *) exit 2;; esac
export PATH="$tmp/claude/node_modules/.bin:$PATH" PYTHONPATH="$tmp/deps"
mkdir -p "$tmp"
stage=admission; lease_pid=; heartbeat_pid=
finish() {
  rc=$?
  trap - EXIT
  if test -n "$heartbeat_pid"; then kill "$heartbeat_pid" 2>/dev/null || true; wait "$heartbeat_pid" 2>/dev/null || true; fi
  python3 - "$tmp" "$stage" "$trial_id" <<'PY'
import json,math,re,sys
from pathlib import Path
root=Path(sys.argv[1]); stage=sys.argv[2]; trial=sys.argv[3]
out={'trial':trial,'status':'failed','stage_code':stage if stage in {'admission','rendezvous','relay','probe','trial'} else 'unknown'}
try:
    value=json.loads((root/'trial/result.json').read_text())
    code=value.get('stage_code')
    if value.get('status')=='failed' and code in {'preflight','certificate','trial','audit','verify','collect'}:
        out={'trial':trial,'status':'failed','stage_code':code}
    elif value.get('status')=='complete' and code=='complete':
        sealed=value.get('sealed_stages');cert=value.get('certificate_sha256');score=value.get('score_sha256');ctx=value.get('context_assertion');total=value.get('total')
        digest=lambda x:isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x)
        if type(sealed) is int and 0<=sealed<=5 and type(total) in (int,float) and math.isfinite(total) and 0<=total<=100.00000001 and digest(cert) and digest(score) and ctx=={'window':272000,'percent':90,'verified_invocations':5}:
            out={'trial':trial,'status':'complete','stage_code':'complete','sealed_stages':sealed,
                 'certificate_sha256':cert,'score_sha256':score,'context_assertion':ctx,'total':total}
except (OSError,ValueError,TypeError):pass
(root/'private-receipt.json').write_text(json.dumps(out)+'\n')
public={k:v for k,v in out.items() if k!='total'}
(root/'receipt.json').write_text(json.dumps(public)+'\n')
print('C9 outcome',out['status'],'stage',out['stage_code'])
PY
  if (( rc == 0 )); then
    if ! python3 "$support/receipt_envelope.py" encrypt \
      --public-receipt "$tmp/receipt.json" --private-receipt "$tmp/private-receipt.json" \
      --enrollment "$tmp/enrollment.json" --trial "$trial_id" --run-id "$GITHUB_RUN_ID" \
      --run-attempt "$GITHUB_RUN_ATTEMPT" --operator-head "$OPERATOR_COMMIT" \
      --recipient-cert "$support/receipt-recipient.pem" \
      --cert-sha256 dc281f29434999e848d5f2f20ac6ec8d4960f870ae0badf43e081945627c09eb \
      --runner-key "$tmp/runner.key" --output "$tmp/score-envelope.der"; then
      echo 'Encrypted C9 receipt could not be generated'
    fi
  fi
  if test -s "$tmp/private-receipt.json"; then
    curl --noproxy '*' --fail --silent --connect-timeout 4 --max-time 12 --retry 5 --retry-all-errors --retry-delay 3 --header 'Content-Type: application/json' \
      --data-binary "@$tmp/private-receipt.json" http://127.0.0.1:18780/result >/dev/null || true
  fi
  if test -n "$lease_pid"; then kill "$lease_pid" 2>/dev/null || true; wait "$lease_pid" 2>/dev/null || true; fi
  exit "$rc"
}
trap finish EXIT

python3 "$support/trial.py" mark --repo "$GITHUB_WORKSPACE/bench" --edition "$RUNNER_TEMP/edition" \
  --campaign "$RUNNER_TEMP/c9-campaign" --marker "$tmp/admission-marker.json"
stage=rendezvous
python3 "$support/rendezvous.py" --output "$tmp" --operator-head "$OPERATOR_COMMIT" \
  --run-id "$GITHUB_RUN_ID" --run-attempt "$GITHUB_RUN_ATTEMPT" --trial "$trial_id" --timeout 1800
unset GITHUB_TOKEN
stage=relay
printf 'ranklab-controller %s\n' "$(cut -d' ' -f1,2 "$tmp/host.pub")" > "$tmp/known-hosts"
ready=
for _ in $(seq 1 60); do
  python3 "$support/lease_proxy.py" --address "$tmp/address.json" --key "$tmp/runner.key" \
    --known-hosts "$tmp/known-hosts" --host-key-alias ranklab-controller --listen-port 18780 >>"$tmp/lease.log" 2>&1 &
  lease_pid=$!
  for _ in $(seq 1 25); do
    if curl --noproxy '*' --fail --silent --max-time 2 http://127.0.0.1:18780/probe >/dev/null; then ready=1; break; fi
    if ! kill -0 "$lease_pid" 2>/dev/null; then break; fi
    sleep 1
  done
  if test "$ready" = 1; then break; fi
  kill "$lease_pid" 2>/dev/null || true; wait "$lease_pid" 2>/dev/null || true
  lease_pid=; sleep 5
done
test "$ready" = 1
stage=probe
curl --noproxy '*' --fail --silent --max-time 8 http://127.0.0.1:18780/probe >/dev/null
stage=trial
export C9_API_KEY=authenticated-loopback
python3 "$support/c9_heartbeat.py" --trial "$trial_id" --run-root "$tmp/trial" &
heartbeat_pid=$!
python3 "$support/trial.py" run --repo "$GITHUB_WORKSPACE/bench" --edition "$RUNNER_TEMP/edition" \
  --campaign "$RUNNER_TEMP/c9-campaign" --marker "$tmp/admission-marker.json" --trial "$tmp/trial" \
  --url http://127.0.0.1:18780/v1/chat/completions --model qwen3.8-flash-next
