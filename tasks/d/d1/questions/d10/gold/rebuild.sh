#!/usr/bin/env bash
# Start from the repository root with an unused directory on a Docker-mountable filesystem.
set -euo pipefail
if [ "$#" != 1 ] || [ -e "$1" ]; then
    echo 'Specify an unused output directory' >&2
    exit 2
fi
gold="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$(git rev-parse --show-toplevel)"
mkdir -p "$1"
out="$(cd "$1" && pwd)"
jobs="${D10_JOBS:-4}"
for v in A B; do
    python "$gold/build.py" "$out/d10-$v" --variant "$v"
    python "$gold/replay.py" "$out/d10-$v" > "$out/d10-parity-$v.json"
done
python "$gold/photograph.py" "$out" "$out/d10-photos" --jobs "$jobs"
python "$gold/verify.py" "$out" "$out/release" --controls --jobs "$jobs"
(cd "$out/release" && sha256sum -c validation/SHA256SUMS)
