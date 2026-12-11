#!/bin/bash
set -euo pipefail
umask 077
support="$GITHUB_WORKSPACE/operator/.github/scripts/ranklab"
tmp="$RUNNER_TEMP/lwm-ranklab"
export PATH="$tmp/claude/node_modules/.bin:$PATH"
export PYTHONPATH="$tmp/deps"
stage=relay
finish() {
  rc=$?
  trap - EXIT
  python3 - "$tmp" "$stage" <<'PY'
import json, math, re, sys
from pathlib import Path
root=Path(sys.argv[1]); stage=sys.argv[2]; partial=[]
out={'trial':'trial-01','status':'failed','stage_code':stage if stage in {'relay','probe','trial','receipt'} else 'unknown'}
try:
    result=json.loads((root/'trial/result.json').read_text())
    candidate=result.get('partial_seal_sha256',[])
    if isinstance(candidate,list) and len(candidate)<=5 and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in candidate):partial=candidate
    code=result.get('stage_code')
    allowed={'preflight','build_runtime','build_participant','trial','calibration','grade','scores','recompute','collect',
             'trial_transport_timeout','trial_tool_arguments','trial_upstream_error','trial_harness','trial_docker',
             'trial_validation','trial_missing_field','trial_permissions','trial_missing_file','trial_timeout',
             'trial_unknown','trial_no_diagnostic'} | {f'rebuild_{n}' for n in range(1,6)}
    safe_code=isinstance(code,str) and (code in allowed or re.fullmatch(r'trial_http_[45][0-9][0-9]',code))
    if result.get('status')=='failed' and safe_code:
        out={'trial':'trial-01','status':'failed','stage_code':code}
    elif result.get('status')=='complete' and code=='complete':
        total=result.get('total');context=result.get('context_assertion')
        seals=result.get('seal_sha256'); scores=result.get('score_row_sha256')
        valid_hashes=lambda xs,n:isinstance(xs,list) and len(xs)==n and all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in xs)
        if (type(total) in (int,float) and math.isfinite(total) and 0<=total<=100.00000001
            and context=={'window':272000,'percent':90,'verified_invocations':5}
            and valid_hashes(seals,5) and valid_hashes(scores,35)):
            out={'trial':'trial-01','status':'complete','stage_code':'complete','total':total,
                 'seal_sha256':seals,'score_row_sha256':scores,'context_assertion':context}
except (OSError,ValueError,TypeError):pass
(root/'receipt.json').write_text(json.dumps(out)+'\n')
(root/'partial.json').write_text(json.dumps({'trial':'trial-01','sealed_stages':len(partial),'seal_sha256':partial})+'\n')
print('RankLab outcome',out['status'],'stage',out['stage_code'])
PY
  if test -s "$tmp/receipt.json"; then
    curl --noproxy '*' --fail --silent --max-time 30 \
      --header 'Content-Type: application/json' --data-binary "@$tmp/receipt.json" \
      http://127.0.0.1:18780/result >/dev/null || true
  fi
  exit "$rc"
}
trap finish EXIT
host="$(python3 -c 'import json,re,sys; x=json.load(open(sys.argv[1])); h=x["hostname"]; t=x.get("transport","websocket"); assert (t=="websocket" and re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)*[.]lhr[.]life",h)) or (t=="tcp" and re.fullmatch(r"[a-z0-9-]+(?:[.][a-z0-9-]+)*[.]pinggy(?:-free)?[.]link",h)); print(h)' "$support/address.json")"
port="$(python3 -c 'import json,sys; x=json.load(open(sys.argv[1]))["port"]; assert type(x) is int and 1024<x<65536; print(x)' "$support/address.json")"
transport="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("transport","websocket"))' "$support/address.json")"
if test "$transport" = tcp; then
  tcp_port="$(python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["transport_port"]; assert type(p) is int and 1024<p<65536; print(p)' "$support/address.json")"
  transport_args=(-p "$tcp_port")
else
  transport_args=(-o "ProxyCommand=python3 $support/arm64-ssh-relay.py client $host")
fi
printf 'ranklab-controller %s\n' "$(cut -d' ' -f1,2 "$support/host.pub")" > "$tmp/known-hosts"
ready=
for _ in $(seq 1 48); do
  if ssh -C -f -N -i "$tmp/runner.key" \
      "${transport_args[@]}" \
      -o "UserKnownHostsFile=$tmp/known-hosts" -o HostKeyAlias=ranklab-controller \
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
stage=probe
curl --noproxy '*' --fail --silent --max-time 8 http://127.0.0.1:18780/probe >/dev/null
export C7_API_KEY=authenticated-loopback
stage=trial
python3 "$support/trial.py" --repo "$GITHUB_WORKSPACE/bench" \
  --trial "$tmp/trial" --model qwen4-35b-a3b --url http://127.0.0.1:18780/v1/chat/completions
stage=receipt
