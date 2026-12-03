#!/bin/sh
set -eu
out=$1
mkdir -p "$out/bin" "$out/services" "$out/infra"
CGO_ENABLED=0 go build -trimpath -buildvcs=false -o "$out/bin/gateway" ./services/gateway-edge/src
CGO_ENABLED=0 go build -trimpath -buildvcs=false -o "$out/bin/dispatcher" ./services/async-dispatcher/src
cp -R platform_runtime "$out/"
for name in order-core pricing-engine ledger-settlement rollup-analytics; do
    mkdir -p "$out/services/$name"
    cp -R "services/$name/src" "$out/services/$name/"
done
cp -R infra/. "$out/infra/"
