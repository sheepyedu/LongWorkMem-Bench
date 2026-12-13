#!/usr/bin/env bash
# From the repository root, with the D1 image available and an unused run directory.
set -euo pipefail
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
gold=tasks/d/d1/questions/d07/gold
root=${1:?Pass a fresh directory under runs/}
if [[ -e "$root" ]]; then echo "Use a new directory" >&2; exit 1; fi
mkdir -p "$root"
for control in reference blank floating-or-clipping flat-card-shortcut; do
    python -m tasks.d.d1.questions control d07 "$root/d07-control-$control" --control "$control"
    python "$gold/replay.py" "$root/d07-control-$control" --store "$root/r-$control"
done
python "$gold/build.py" "$root/d07-final"
python "$gold/replay.py" "$root/d07-final" --store "$root/r-final"
for index in 6 8; do
    python "$gold/build.py" "$root/d07-isolated-$index" --prefix-run "$root/d07-final" --start "$index"
done
python "$gold/portfolio.py" "$root/d07-final/snapshots/8" "$root/prints" --jobs "${D07_JOBS:-1}"
python "$gold/package.py" "$root" "$root/release"
