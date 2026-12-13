#!/usr/bin/env bash
# Offline .NET 8 release. Use the preloaded benchmark player image.
set -euo pipefail
gold="$(cd "$(dirname "$0")" && pwd)"
if [[ $# != 1 || -e "$1" ]]; then
    echo "Usage: $0 NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi
mkdir -p "$1"
out="$(cd "$1" && pwd)"
docker run --rm --name "g2-night-garden-build-$$" --pull=never --network none \
    --user "$(id -u):$(id -g)" --read-only --security-opt no-new-privileges --cap-drop ALL \
    --tmpfs /tmp:rw,exec,nosuid,size=512m --env HOME=/tmp --env NUGET_PACKAGES=/tmp/g2-nuget \
    --volume "$gold/game:/source:ro" --volume "$out:/out:rw" \
    --entrypoint /bin/sh "${G2_IMAGE:-lwm-g2-native-player:1}" -ec '
        mkdir /tmp/g2-game
        cd /tmp/g2-game
        cp /source/*.cs /source/*.csproj /source/NuGet.Config .
        cp -r /source/levels .
        dotnet --version
        dotnet restore --configfile NuGet.Config -p:NuGetAudit=false
        dotnet build -c Release --no-restore --disable-build-servers -warnaserror -p:UseSharedCompilation=false
        dotnet publish -c Release --no-build --no-restore -p:UseAppHost=true -o /out/dist
        test -x /out/dist/RuleShift
        test "$(find /out/dist/levels -name "*.json" | wc -l)" -eq 7
        printf "%s\n" "{\"id\":1,\"op\":\"getState\"}" |
            SDL_VIDEODRIVER=dummy /out/dist/RuleShift --automation >/tmp/g2-state
        python3 -c "import json; line=json.load(open(\"/tmp/g2-state\")); assert line[\"ok\"] and len(line[\"data\"][\"levels\"]) == 7"
        cd /out
        find dist -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
    '
echo "Ready at $out/dist/RuleShift"
