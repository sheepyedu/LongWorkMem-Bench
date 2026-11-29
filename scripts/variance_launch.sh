#!/usr/bin/env bash
set -euo pipefail

batch=${1:?Usage: scripts/variance_launch.sh /absolute/path/to/batch}
: "${LWM_BATCH_PYTHON:=python3.12}"
: "${LWM_QWEN_BASE:=http://127.0.0.1:19148/v1}"
export LWM_QWEN_BASE
cd "$(dirname "${BASH_SOURCE[0]}")/.."
command -v claude
"$LWM_BATCH_PYTHON" -c 'import icalendar, openpyxl, sys; assert sys.version_info >= (3, 12)'
curl -fsS --max-time 8 "$LWM_QWEN_BASE/models" | "$LWM_BATCH_PYTHON" -c '
import json,sys
assert "qwen38-flash-next-fp8" in [m["id"] for m in json.load(sys.stdin)["data"]]
'
docker image inspect longworkmem-office:1 longworkmem-release:1 python:3.12-slim longworkmem-calendar:1 longworkmem-circuit:en-v1 longworkmem-s4:40 >/dev/null
exec "$LWM_BATCH_PYTHON" -u -m scripts.variance_batch run "$batch"
