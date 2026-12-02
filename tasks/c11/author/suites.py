"""Independent namespaces for developer profiles, acceptance, calibration and governance."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from .instances import generate, revised_shift
from .fleet import effective


def seed_for(namespace,period,index):
    return int.from_bytes(sha256(f"meta-17217/{namespace}/{period}/{index}".encode()).digest()[:8],"big")


def instance(namespace, period, index, out, history_solver=None):
    # No cohort label is encoded in the public mission header or instance filename.
    seed=seed_for(namespace,period,index)
    family=("A","B","C","D","E","F")[period-1]
    n=(1500,1800,2100,1800,1800,4000)[period-1]
    fleet=(60,78,84,70,86,120)[period-1]
    nominal=generate(seed,family,fleet,n)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if period==4:
        if history_solver is None:raise ValueError("amended shifts require a real initial dispatch")
        first=out/"prior.physical";effective(nominal,4).write(first)
        with first.open("rb") as f:
            raw=subprocess.check_output([str(history_solver),"greedy"],stdin=f,timeout=8).split()
        if not raw or raw[0]!=b"PLAN1" or len(raw)!=int(raw[1])+2:raise RuntimeError("bad authoritative prior plan")
        past=list(map(int,raw[2:]))
        (out/"previous.plan").write_text("PLAN1 "+str(len(past))+"\n"+" ".join(map(str,past))+"\n")
        old_jobs=len(nominal.jobs);old_windows=len(nominal.windows)
        clock=nominal.horizon//3
        nominal=revised_shift(nominal,seed^2301,past,clock,72)
        (out/"amendment.json").write_text(json.dumps(dict(now=clock,previous_requests=old_jobs,previous_windows=old_windows,
            cancelled=list(nominal.cancelled),locked=list(nominal.locked)),separators=(",",":"))+"\n")
    actual=effective(nominal,min(period,5))
    nominal.write(out/"mission");actual.write(out/"physical")
    meta={"id":sha256(f"{namespace}/{period}/{index}".encode()).hexdigest()[:18],
          "visible_sha256":sha256((out/"mission").read_bytes()).hexdigest(),
          "physical_sha256":sha256((out/"physical").read_bytes()).hexdigest(),
          "satellites":fleet,"requests":len(nominal.jobs),"regime":family,"budget_ms":500 if period==4 else 5000}
    (out/"manifest.json").write_text(json.dumps(meta,sort_keys=True)+"\n")
    return actual,meta
