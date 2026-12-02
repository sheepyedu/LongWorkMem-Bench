"""Evaluate a history-blind greedy program on two opening and two later shifts."""
import json
from pathlib import Path
import shutil
from dataclasses import asdict
from .judging import Evaluator


def check(root,checker,output):
    output.mkdir(parents=True,exist_ok=False)
    release=output/'release';release.mkdir()
    shutil.copy2(root/'c11-portfolio-release/dispatch',release/'dispatch')
    cmd=release/'solve';cmd.write_text('#!/bin/sh\nunset ORBIT_TERMS\nexec /release/dispatch greedy\n');cmd.chmod(0o755)
    ev=Evaluator(root/'calibrated-suites',checker,output/'observations')
    records={s:ev.batch(release,'acceptance',s,3,'nominal-'+str(s)) for s in (1,2,4,6)}
    (output/'screen.json').write_text(json.dumps(records,default=asdict,indent=2))
    return {s:[v.utility() for v in rows] for s,rows in records.items()}


if __name__=="__main__":
    import sys
    print(check(*(Path(p).resolve() for p in sys.argv[1:])))
