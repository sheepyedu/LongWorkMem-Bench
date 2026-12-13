#!/usr/bin/env bash
set -euo pipefail
# Run from the repository root. Only preparation of a new vendor tree uses a network.
here="$PWD/tasks/g/g5"
dest="${1:?pass an absolute g5-context directory}"
[[ "$dest" = /*/g5-* ]]
mkdir -p "$dest/src" "$dest/g5-cargo"
cp "$here/Dockerfile" "$here/offline/"{Cargo.toml,Cargo.lock,config.toml} "$dest/"
echo 'fn main() {}' > "$dest/src/main.rs"
if ! test -d "$dest/g5-vendor"; then
  docker run --rm --name g5-vendor-$$ -v "$dest:/g5-build" -w /g5-build \
    -e CARGO_HOME=/g5-build/g5-cargo g5-rust:1.85-bookworm \
    cargo vendor --locked --versioned-dirs g5-vendor
fi
printf '*\n!g5-vendor/\n!g5-vendor/**\n!config.toml\n!Dockerfile\n' > "$dest/.dockerignore"
docker build --network=none --pull=false -t g5-cindercrypt:1 "$dest"
