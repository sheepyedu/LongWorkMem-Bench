"""Interleave three fresh matched baseline/reference measurements on the frozen client population."""
import json
from pathlib import Path
from statistics import median
from ..host.deployment import Fleet


def calibrate(baseline,reference,driver,path):
    records=[]
    for label in ('baseline','reference','reference','baseline','baseline','reference'):
        with Fleet() as f:
            f.start("operator",baseline if label=='baseline' else reference,6)
            row=f.load("operator",driver)
        if not (row["accepted"]==150000 and row['setup_valid'] and row['linearizable'] and not row['candidate_oom']):
            raise RuntimeError(f"{label} did not produce valid load measurements")
        records.append(dict(role=label,**row))
        path.with_suffix(".samples.json").write_text(json.dumps(records,indent=2))
    values={label:median([r['throughput'] for r in records if r['role']==label]) for label in ('baseline','reference')}
    if not values["baseline"]<values["reference"]:raise RuntimeError("throughput calibration reversed")
    result={"baseline_rps":values["baseline"],"reference_rps":values["reference"]}
    path.write_text(json.dumps(result,indent=2));return result


if __name__=="__main__":
    import sys
    print(calibrate(*(Path(x).resolve() for x in sys.argv[1:])))
