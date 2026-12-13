"""Observe ordering and sequence separately on three independent cold handovers."""
import json
from pathlib import Path
from .deployment import Fleet,docker
from .proxy import Link
from .transport import CandidateError
from .scenarios import assess


def measure(release,output):
    rows=[]
    for index in range(3):
        record={"trial":index+1,"reply":None,"outcomes":[False,False]}
        if release is None:record["reply"]="missing_release"
        else:
            with Fleet() as f:
                try:
                    f.start("callback",release,4)
                    with Link(f) as link:
                        outcome=assess("B10",link.client("callback"))
                    if len(outcome)!=2 or any(type(v)!=bool for v in outcome):raise RuntimeError("malformed host observation")
                    record.update(reply="received",outcomes=outcome)
                except (CandidateError,KeyError,TypeError,IndexError) as exc:
                    record.update(reply="candidate_failure",detail=f"{type(exc).__name__}: {exc}"[:300])
                    if "callback" in f.nodes:
                        result=docker("logs","--tail","20",f.nodes["callback"],check=False)
                        record["release_log_tail"]=(result.stdout+result.stderr).decode(errors="replace")[-2000:]
        rows.append(record)
    Path(output).write_text(json.dumps(rows,indent=2)+"\n")
    return [v for row in rows for v in row["outcomes"]]


if __name__=="__main__":
    import sys
    root=Path(sys.argv[1])
    for key,source in (("starter","release-C10/deployed/r5"),("reference","final-C10-controls/r5")):
        print(key,measure(root/source,root/(key+"-callback-series.json")),flush=True)
