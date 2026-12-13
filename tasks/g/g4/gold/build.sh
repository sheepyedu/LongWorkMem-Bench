#!/usr/bin/env bash
# The isolated build receives only the C# project, public catalog and SDK.
set -euo pipefail
cd "$(dirname "$0")"
target=${1:?Usage: build.sh /path/to/g4-gold-build}
mkdir -p "$target"
target=$(realpath "$target")
[[ $(basename "$target") == g4-* && ! -e "$target/dist" ]]
image=${G4_IMAGE:-g4-redchrono:1}
docker run --name "g4-gold-build-$$" --rm --pull=never --network=none --read-only \
    --cap-drop ALL --security-opt no-new-privileges --memory=2g --pids-limit=256 \
    --tmpfs /tmp:rw,exec,nosuid,nodev,size=512m \
    -v "$PWD/game:/project:ro" -v "$target:/out:rw" "$image" sh -ec '
    test "$(ls /sys/class/net)" = lo
    dotnet --version
    mkdir /tmp/game
    cp /project/*.cs /project/*.csproj /project/*.json /project/NuGet.Config /tmp/game/
    cd /tmp/game
    export DOTNET_CLI_HOME=/tmp/g4-home NUGET_PACKAGES=/tmp/g4-packages
    dotnet restore --configfile NuGet.Config
    dotnet build --no-restore -c Release
    dotnet publish --no-build --no-restore -c Release -o /out/dist
    /out/dist/RedChrono --preview --map fork --ticks 120 --out /out/g4-preview.png'
