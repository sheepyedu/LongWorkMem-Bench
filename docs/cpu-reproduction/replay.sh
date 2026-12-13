#!/usr/bin/env bash
# Execute on the Docker daemon host. Source tree and results stay separate.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
[ "$#" = 4 ] || { echo 'usage: bash replay.sh KIT_TAR NEW_LOCAL_DIRECTORY WORKER_CPU JUDGE_CPU' >&2; exit 2; }
kit=$(realpath "$1")
out=$(realpath -m "$2")
worker=$3
judge=$4
cd "$(dirname "$0")"
here=$PWD
[[ "$worker" =~ ^(0|[1-9][0-9]*)$ && "$judge" =~ ^(0|[1-9][0-9]*)$ && "$worker" != "$judge" ]]
[ "$(uname -sm)" = 'Linux x86_64' ]
[ "$(docker info --format '{{.OSType}}/{{.Architecture}}/{{.Driver}}')" = linux/x86_64/overlay2 ]
python3 -c 'import sys; sys.exit(sys.version_info < (3,11))'
sha256sum -c --quiet reference.sha256
[ "$(sha256sum < "$kit" | cut -d' ' -f1)" = "$(cut -d' ' -f1 kit.sha256)" ] || { echo 'Frozen kit hash mismatch' >&2; exit 1; }
mkdir "$out"
mkdir "$out/assets" "$out/records"
tar -xf "$kit" -C "$out/assets"
(
  cd "$out/assets"
  sha256sum -c "$here/c7/packages.sha256"
  sha256sum -c "$here/c7/raw.sha256"
)
# Never replace an unrelated local Docker tag.
ensure_image() {
  local id=$1 tag=$2 archive=$3
  if ! docker image inspect "$id" >/dev/null 2>&1; then
    if docker image inspect "$tag" >/dev/null 2>&1; then
      echo "A different image uses $tag. Use a separate Docker daemon." >&2
      exit 1
    fi
    docker image load -i "$out/assets/$archive"
  fi
  [ "$(docker image inspect "$id" --format '{{.Id}}')" = "$id" ]
}
ensure_image sha256:d497f3e5689c500c07dd6c13dee73cd21ed4da604e09ecd99059843c09ab8cd6 python:3.12-slim python-amd64.tar.gz
ensure_image sha256:5fe821f0cff596fb0c64c8cb988f026a3aa15cd643773abf9f2a573ca747c005 lwm-c7-c493:runtime c7-runtime.tar.gz
bash c6/run.sh "$here/../.." "$out/assets" "$out/records/c6.json" "$worker"
python3 c7/replay.py "$out/assets" "$out/c7" --worker "$worker" --judge "$judge"
# Recompute the reference, too, using the same frozen costs and raw histograms.
mkdir "$out/reference"
cp c7/baseline/*.json "$out/reference/"
tar -xzf "$out/assets/c7-baseline-raw.tar.gz" -C "$out/reference"
ln -s ../c7/kit "$out/reference/kit"
python3 c7/verify.py "$out/reference" --raw >/dev/null
cp "$out"/c7/{receipts,histograms,summary}.json "$out/records/"
python3 assess.py "$out/records" > "$out/assessment.json"
cat "$out/assessment.json"
tar -czf "$out/review.tar.gz" -C "$out" records assessment.json c7/raw
sha256sum "$out/review.tar.gz"
