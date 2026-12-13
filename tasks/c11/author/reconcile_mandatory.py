"""Recompute readiness credit from original observed plans and the immutable mandatory prefix."""
import json
from pathlib import Path
import tempfile
from .wire import read_mission
from .score import Trial,measure
from .profile.probe import validate


def update(run,cohorts,checker):
    raw=json.loads((run/"host-evidence.json").read_text())
    def rebuild(obj):
        if isinstance(obj,dict):
            if {'case','valid','value','baseline','reference','upper'}<=set(obj):return Trial(**obj)
            return {k:rebuild(v) for k,v in obj.items()}
        if isinstance(obj,list):return [rebuild(v) for v in obj]
        return obj
    for i,v in enumerate(raw["O3"]):
        case=cohorts/f"final-amendment/04/{i:03}"
        if json.loads((case/'controls.json').read_text())['id']!=v['case']:raise RuntimeError("receipt identity mismatch")
        m=read_mission(case/'physical')
        data=(f"PLAN1 {len(m.locked)}\n"+" ".join(map(str,m.locked))).encode()
        with tempfile.TemporaryDirectory() as t:
            base=validate(checker,case/'physical',data,Path(t))
        if not base['valid']:raise RuntimeError("invalid minimum plan")
        v["inherited"]=base['value']
    revised=measure(rebuild(raw))
    (run/"inherited-value-recheck.json").write_text(json.dumps({"evidence":raw["O3"],"score":revised},indent=2))
    return revised["total"]


if __name__=="__main__":
    import sys
    print(update(*(Path(p).resolve() for p in sys.argv[1:])))
