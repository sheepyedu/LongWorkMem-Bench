#!/usr/bin/env bash
# Usage: bash run.sh REPOSITORY EXPORT_DIR OUTPUT_JSON [CPU]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=${1:?repository root}
assets=${2:?directory containing timer}
out=${3:?new JSON output path}
cpu=${4:-6}
[ ! -e "$out" ] || { echo 'choose a new output file' >&2; exit 1; }
image=sha256:d497f3e5689c500c07dd6c13dee73cd21ed4da604e09ecd99059843c09ab8cd6
[ "$(docker info --format '{{.OSType}}/{{.Architecture}}/{{.Driver}}')" = linux/x86_64/overlay2 ] ||
    { echo 'requires a native Linux x86_64 Docker daemon with overlay2' >&2; exit 1; }
[ "$(docker image inspect "$image" --format '{{.Id}} {{.Os}}/{{.Architecture}}')" = "$image linux/amd64" ]
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
install -m 644 "$here/probe.py" "$repo/tasks/c6/reference/engine.py" \
    "$repo/tasks/c6/image/linux_timer.c" "$stage/"
install -m 755 "$assets/timer" "$stage/"
chmod 755 "$stage"
(cd "$stage" && sha256sum --check "$here/SHA256SUMS" --quiet)
docker run --rm --network none --cpuset-cpus "$cpu" --cpus 1 \
    --memory 128m --memory-swap 128m --pids-limit 32 --user 65534:65534 \
    --cap-drop ALL --security-opt no-new-privileges \
    -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONHASHSEED=1 \
    -v "$stage:/diag:ro" "$image" python /diag/probe.py > "$stage/data.json"
python3 "$here/check.py" --record "$stage/data.json" "$out" "$cpu"
