#!/bin/sh
set -eu
# Build with the wheelhouse for the selected office base, including on offline Docker daemons.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
base=longworkmem-office:1
arch=$(docker image inspect "$base" --format '{{.Architecture}}')
case "$arch" in arm64) arch=aarch64 ;; amd64) arch=x86_64 ;; *) exit 2 ;; esac
cp "$(dirname "$0")/Dockerfile" "$work/Dockerfile"
python3 -m pip download --only-binary=:all: --platform "manylinux2014_$arch" --python-version 312 --implementation cp --abi cp312 --dest "$work/wheels" pandas==2.2.3 numpy==2.2.6 python-dateutil==2.9.0.post0 pytz==2025.2 tzdata==2025.2 six==1.17.0
docker build --pull=false -t longworkmem-w9-office:2 "$work"

