#!/usr/bin/env bash
# Entry point for the static Linux release. Run from any directory.
set -euo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
out="$(realpath -m "${1:-$src/../../../../runs/g5-gold}")"
[[ $(basename "$out") == g5-* ]] || { echo 'Choose a g5-prefixed output directory.' >&2; exit 2; }
mkdir -p "$out"/{g5-target,dist,g5-tmp}
# A new checkout or extracted archive omits the empty directory. Docker
# cannot create the nested bind mount after mounting its parent read-only.
mkdir -p "$src/g5-target"
image="${G5_IMAGE:-g5-cindercrypt:1}"
args=(run --rm --pull=never --network=none --read-only --memory=3g --pids-limit=160
    --tmpfs /tmp:rw,nosuid,nodev,size=384m
    -v "$src:/workspace/game:ro" -v "$out/g5-target:/workspace/game/g5-target:rw"
    -w /workspace/game)
if [[ "${2:-}" == test ]]; then
    docker "${args[@]}" --name "g5-gold-test-$$" "$image" cargo test --release --offline --locked
fi
docker "${args[@]}" --name "g5-gold-build-$$" "$image" cargo build --release --offline --locked
install -m 755 "$out/g5-target/x86_64-unknown-linux-gnu/release/cindercrypt" "$out/dist/cindercrypt"
sha256sum "$out/dist/cindercrypt"
