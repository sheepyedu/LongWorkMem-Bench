#!/bin/bash
set -euo pipefail
umask 077
test "$(uname -m)" = aarch64
test "$(nproc)" -ge 4
tmp="$RUNNER_TEMP/lwm-c10"
mkdir "$tmp"
python3 -m pip install --quiet --only-binary=:all: --target "$tmp/deps" \
  websockets==15.0.1 numpy==1.26.4 scipy==1.12.0
PYTHONPATH="$tmp/deps:$GITHUB_WORKSPACE/bench" python3 -c 'import scripts.c10_claude.grade'
npm install --silent --prefix "$tmp/claude" @anthropic-ai/claude-code@2.1.341
"$tmp/claude/node_modules/.bin/claude" --version
sudo python3 - <<'PY2'
import json
from pathlib import Path
p=Path("/etc/docker/daemon.json")
settings=json.loads(p.read_text()) if p.exists() else {}
settings.setdefault("features", {})["containerd-snapshotter"]=True
p.write_text(json.dumps(settings)+"\n")
PY2
sudo systemctl restart docker
test "$(docker info --format '{{.CgroupVersion}}')" = 2
export DOCKER_CONTEXT=default
mkdir "$tmp/release"
release=https://github.com/sheepyedu/LongWorkMem-Bench/releases/download/c10-v3.2
for name in SHA256SUMS c10-3.2-host.tar.gz c10-3.2-linux-arm64-images.tar.gz; do
  curl --fail --location --retry 3 "$release/$name" -o "$tmp/release/$name"
done
(cd "$tmp/release" && sha256sum -c SHA256SUMS)
docker load -i "$tmp/release/c10-3.2-linux-arm64-images.tar.gz"
(umask 022; cd "$GITHUB_WORKSPACE/bench" && python3 -m scripts.c10_review.kit install "$tmp/release/c10-3.2-host.tar.gz" "$tmp/frozen")
support="$GITHUB_WORKSPACE/operator/.github/scripts/commerce-train"
if (umask 022; PYTHONPATH="$tmp/deps:$GITHUB_WORKSPACE/bench" python3 "$support/native-probe.py" \
    "$tmp/frozen/freeze.json" "$tmp") >"$tmp/native-workshop.log" 2>&1; then
  cat "$tmp/native-workshop-receipt.json"
else
  python3 - "$tmp" <<'PY3'
from pathlib import Path
import json
import sys

root=Path(sys.argv[1])
file=root/"native-workshop-receipt.json"
result=json.loads(file.read_text()) if file.exists() else {"status":"failed","stage":"load_probe"}
with (root/"native-workshop.log").open('rb') as log:
    log.seek(max(0,log.seek(0,2)-65536))
    errors=log.read().lower()
known={b"no such image":"image_reference",b"permission denied":"permission",
       b"no space left on device":"storage",b"read-only file system":"read_only",
       b"cannot connect to the docker daemon":"daemon",b"invalid reference format":"reference_format",
       b"module not found":"dependency",b"modulenotfounderror":"dependency"}
result["environment_signals"]=sorted({name for text,name in known.items() if text in errors})
file.write_text(json.dumps(result)+"\n")
print(json.dumps(result))
PY3
  exit 78
fi
ssh-keygen -q -t ed25519 -N '' -f "$tmp/runner.key"
python3 - "$tmp" <<'PY'
import json
import os
from pathlib import Path
import sys
tmp = Path(sys.argv[1])
receipt = {"trial": os.environ["C10_TRIAL_ID"], "commit": os.environ["RANKLAB_OPERATOR_COMMIT"],
           "run_id": int(os.environ["GITHUB_RUN_ID"]),
           "run_attempt": int(os.environ["GITHUB_RUN_ATTEMPT"]),
           "runner_key": (tmp/"runner.key.pub").read_text().split()[:2]}
(tmp/"enrollment.json").write_text(json.dumps(receipt) + "\n")
PY
