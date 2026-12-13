#!/bin/sh
set -eu
out=$(mkdir -p "$1" && cd "$1" && pwd)
cd "$(dirname "$0")"
CGO_ENABLED=0 go build -trimpath -buildvcs=false -o "$out/dispatch" ./cmd/dispatch/main.go
cp service.py "$out/"
mkdir -p "$out/settlement"
cp settlement/*.py "$out/settlement/"
if [ -d extensions ]; then cp -R extensions "$out/"; fi
