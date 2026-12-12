#!/usr/bin/env bash
# Run in repository root after configuring Blender and the D17 image.
set -euo pipefail
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
G=tasks/d/d9/gold
R=${1:-d17-local/d17-gold-rebuild}
test ! -e "$R"
python "$G/build.py" "$R" 10
for n in 4 7; do
 python "$G/build.py" "$R-iso$n" "$n" "$n" "$R"
done
python "$G/verify.py" "$R"
python "$G/inventory.py" "$R" >"$R-independent/redhood_spec.json"
python "$G/clearance.py" "$R"
python "$G/portfolio.py" "$R"
