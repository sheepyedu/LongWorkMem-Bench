#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/ranklab"
tmp="$RUNNER_TEMP/lwm-ranklab"
recovery="$GITHUB_WORKSPACE/arm-recovery/scripts/native_arm_recovery"
export PATH="$tmp/claude/node_modules/.bin:$PATH"
export PYTHONPATH="$tmp/deps"
stage=relay
lease_pid=
heartbeat_pid=
write_receipts() {
  python3 -I - "$tmp" "$stage" "$C7_TRIAL_ID" "$(dirname "${BASH_SOURCE[0]}")" <<'PY'
import json, math, re, sys
from pathlib import Path
root=Path(sys.argv[1]); stage=sys.argv[2]; trial=sys.argv[3]; partial=[]
if trial not in {'trial-01', 'trial-02', 'trial-03', 'trial-04'}:
    raise ValueError('Unsupported C7 retry identity')
root.mkdir(mode=0o700, parents=True, exist_ok=True)
out={'trial':trial,'status':'failed','stage_code':stage if stage in {'relay','probe','trial','receipt'} else 'unknown'}
try:
    result=json.loads((root/'trial/result.json').read_text())
    if not isinstance(result, dict): raise ValueError('invalid result')
    candidate=result.get('partial_seal_sha256',[])
    if isinstance(candidate,list) and len(candidate)<=5 and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in candidate):partial=candidate
    code=result.get('stage_code')
    allowed={'preflight','build_runtime','build_participant','trial','calibration','grade','scores','recompute','collect',
             'trial_transport_timeout','trial_tool_arguments','trial_upstream_error','trial_harness','trial_docker',
             'trial_validation','trial_missing_field','trial_permissions','trial_missing_file','trial_timeout',
             'trial_unknown','trial_no_diagnostic'} | {f'rebuild_{n}' for n in range(1,6)}
    safe_code=isinstance(code,str) and (code in allowed or re.fullmatch(r'trial_http_[45][0-9][0-9]',code))
    if result.get('status')=='failed' and safe_code:
        out={'trial':trial,'status':'failed','stage_code':code}
    elif result.get('status')=='complete' and code=='complete':
        total=result.get('total');context=result.get('context_assertion')
        seals=result.get('seal_sha256'); scores=result.get('score_row_sha256')
        valid_hashes=lambda xs,n:isinstance(xs,list) and len(xs)==n and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in xs)
        if (type(total) in (int,float) and math.isfinite(total) and 0<=total<=100.00000001
            and context=={'window':272000,'percent':90,'verified_invocations':5}
            and valid_hashes(seals,5) and valid_hashes(scores,35)):
            out={'trial':trial,'status':'complete','stage_code':'complete','total':total,
                 'seal_sha256':seals,'score_row_sha256':scores,'context_assertion':context}
except (OSError, ValueError, TypeError):
    # The receipt-only step starts a new shell after a hosted cancellation.
    # Recover evidence from the worker without inferring a score.
    if (root / 'trial/private').is_dir():
        sys.path.insert(0, str(Path(sys.argv[4]).resolve()))
        from trial import interrupted_trial
        out['stage_code'], partial = interrupted_trial(root / 'trial')
(root/'receipt.json').write_text(json.dumps(out)+'\n')
(root/'partial.json').write_text(json.dumps({'trial':trial,'sealed_stages':len(partial),'seal_sha256':partial})+'\n')
print('RankLab outcome',out['status'],'stage',out['stage_code'])
PY
}

if [[ "${1:-}" == "--receipt-only" ]]; then
  if ! test -s "$tmp/receipt.json" || ! test -s "$tmp/partial.json"; then
    write_receipts
  fi
  exit 0
fi

test -f "$recovery/c7_live.py"
finish() {
  rc=$?
  trap - EXIT
  write_receipts
  if test -s "$tmp/receipt.json"; then
    curl --noproxy '*' --fail --silent --connect-timeout 4 --max-time 15 --retry 6 --retry-all-errors --retry-delay 3 \
      --header 'Content-Type: application/json' --data-binary "@$tmp/receipt.json" \
      http://127.0.0.1:18780/result >/dev/null || true
  fi
  if test -n "$heartbeat_pid"; then kill "$heartbeat_pid" 2>/dev/null || true; wait "$heartbeat_pid" 2>/dev/null || true; fi
  if test -n "$lease_pid"; then kill "$lease_pid" 2>/dev/null || true; wait "$lease_pid" 2>/dev/null || true; fi
  exit "$rc"
}
trap finish EXIT
python3 "$support/bootstrap-signed.py" "$recovery" "$support/$C7_TRIAL_ID.pub" "$tmp/address.json" \
  --trial "$C7_TRIAL_ID" --run-id "$GITHUB_RUN_ID" --run-attempt "$GITHUB_RUN_ATTEMPT" \
  --head "$RANKLAB_OPERATOR_COMMIT" --target "$RANKLAB_LEASE_TARGET" --timeout 5400
printf 'ranklab-controller %s\n' "$(cut -d' ' -f1,2 "$support/$C7_TRIAL_ID.pub")" > "$tmp/known-hosts"
ready=
for _ in $(seq 1 12); do
  LWM_C7_DISCOVERY_GITHUB_TOKEN="$RANKLAB_DISCOVERY_TOKEN" \
  python3 "$recovery/lease_proxy.py" --address "$tmp/address.json" \
    --key "$tmp/runner.key" --known-hosts "$tmp/known-hosts" \
    --host-key-alias ranklab-controller --listen-port 18780 \
    --discover-trial "$C7_TRIAL_ID" --discover-run-id "$GITHUB_RUN_ID" \
    --discover-attempt "$GITHUB_RUN_ATTEMPT" --discover-head "$RANKLAB_OPERATOR_COMMIT" \
    --discover-host-key "$support/$C7_TRIAL_ID.pub" >>"$tmp/lease.log" 2>&1 &
  lease_pid=$!
  deadline=$((SECONDS + 90))
  while (( SECONDS < deadline )); do
    if curl --noproxy '*' --fail --silent --max-time 7 http://127.0.0.1:18780/probe >/dev/null; then ready=1; break; fi
    if ! kill -0 "$lease_pid" 2>/dev/null; then break; fi
    sleep 1
  done
  if test "$ready" = 1; then break; fi
  kill "$lease_pid" 2>/dev/null || true
  wait "$lease_pid" 2>/dev/null || true
  lease_pid=
  sleep 5
done
test "$ready" = 1
stage=probe
curl --noproxy '*' --fail --silent --max-time 15 --retry 2 --retry-all-errors http://127.0.0.1:18780/probe >/dev/null
unset RANKLAB_DISCOVERY_TOKEN
export C7_API_KEY=authenticated-loopback
export LWM_C7_RECOVERY_ROOT="$recovery"
export LWM_C7_TOOL_OBSERVABILITY=1
stage=trial
python3 "$recovery/c7_heartbeat.py" --tool-status --trial "$C7_TRIAL_ID" --run-root "$tmp/trial" \
    --url http://127.0.0.1:18780/progress >"$tmp/heartbeat.log" 2>&1 &
heartbeat_pid=$!
python3 "$support/trial.py" --repo "$GITHUB_WORKSPACE/bench" \
  --trial "$tmp/trial" --model qwen4-35b-a3b --url http://127.0.0.1:18780/v1/chat/completions
stage=receipt
