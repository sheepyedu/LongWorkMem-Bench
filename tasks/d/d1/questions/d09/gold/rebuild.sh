#!/usr/bin/env bash
# From the repository root, with the D1 image available and an unused run directory.
set -euo pipefail
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
gold=tasks/d/d1/questions/d09/gold
root=${1:?Pass a fresh directory under runs/}
if [[ -e "$root" ]]; then echo "Use a new directory" >&2; exit 1; fi
mkdir -p "$root"
for control in reference blank floating-or-clipping flat-card-shortcut; do
    python -m tasks.d.d1.questions control d09 "$root/d09-control-$control" --control "$control"
    python "$gold/replay.py" "$root/d09-control-$control" --store "$root/r-$control"
done
python "$gold/build.py" "$root/d09-final"
python "$gold/replay.py" "$root/d09-final" --store "$root/r-final"
for index in 6 8; do
    python "$gold/build.py" "$root/d09-isolated-$index" --prefix-run "$root/d09-final" --start "$index"
done
python "$gold/portfolio.py" "$root/d09-final/snapshots/8" "$root/prints" --jobs "${D09_JOBS:-1}"
python "$gold/continuity.py" "$root/d09-final/snapshots/8" "$root/continuity.json"
python "$gold/negatives.py" "$root/d09-final/snapshots/8" "$root/negatives.json"
python "$gold/motion.py" "$root/d09-final/snapshots/8" "$root/motion" --jobs "${D09_JOBS:-1}"
python "$gold/package.py" "$root" "$root/release"
