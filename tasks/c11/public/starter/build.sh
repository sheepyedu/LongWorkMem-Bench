#!/bin/sh
set -eu
mkdir -p "$1"
out=$(cd "$1" && pwd)
cd "$(dirname "$0")"
if [ "${ORBIT_LANGUAGE:-cpp}" = rust ]; then
    objects=$(mktemp -d)
    trap 'rm -rf "$objects"' EXIT
    for crate in fixedbitset smallvec; do
        set --
        if [ "$crate" = fixedbitset ]; then set -- --cfg 'feature="std"'; fi
        rustc "$@" --edition=2018 --crate-type=rlib --crate-name "$crate" -O "sdk/rust/vendor/$crate/lib.rs" -o "$objects/lib$crate.rlib"
    done
    for target in solve inspect; do
        rustc --edition=2021 -A dead_code -O --extern "fixedbitset=$objects/libfixedbitset.rlib" --extern "smallvec=$objects/libsmallvec.rlib" "src/$target.rs" -o "$out/$target"
    done
    exit 0
fi
${CXX:-g++} -I sdk -O2 -std=c++17 -fno-omit-frame-pointer -Wall src/solve.cpp -o "$out/solve"
