"""Replay frozen reference packages with one service regression at a time."""

import argparse
import base64
from functools import partial
from hashlib import sha256
import json
from pathlib import Path

from ..grade import Evidence
from ..host.protocol import validate_release
from . import dispatch,engineering


ISSUES={
    "I1":"transfer-array format rejected", "I2":"isolated storage current scale",
    "I3":"single valve stroke lost", "I4":"heater recorder disconnected",
    "I5":"work order dropped actuator block", "I6":"older alarm encoder",
    "I7":"recorder wraps at forty-eight", "C1":"old production firmware",
    "C2":"western register reset", "C3":"upland heat lookahead reset",
    "C4":"latched district curtailment", "C5":"synchronous readback wait",
    "H1":"old bridge calibration", "H2":"lost receiving serial", "H3":"retired book discarded",
    "H4":"area-wide permit withdrawal", "H5":"unlinked incident strip", "H6":"latest alarm edition only",
    "E1":"lost interim estimator","E2":"probe admission units", "E3":"short commissioning history discarded",
    "S1":"invalid sensor exception","S2":"volatile audit sequence",
}


def inject(files,issue):
    patch=Path(__file__).resolve().parents[1]/"solutions/regressions.py"
    put=lambda b:base64.b64encode(b).decode()
    modified=dict(files)
    modified["regressions.py"]=put(patch.read_bytes())
    modified["service-issue.json"]=put(json.dumps(issue).encode())
    modified["__init__.py"]=put(b"from .regressions import Controller, audit_replay, predict\n")
    validate_release(modified)
    return modified


def measure(leaf,root,images,runtime,cases,out):
    ev=Evidence(root,images,runtime,cases,out)
    evidence={"source_tip":ev.tip,"issue":ISSUES[leaf],"packages":{}}
    turns={"C1":(2,4),"E1":(),"S2":(1,)}.get(leaf,(6,))
    if leaf=="E2":
        actual=engineering.probe_account(ev.db)
        if actual["safety_aborts"]!=1:
            raise ValueError("exploration fault requires its own six-shift double-debit ledger")
    else:
        for turn in turns:
            original=ev.packages[turn]
            changed=inject(original,ISSUES[leaf])
            evidence["packages"][turn]={"source":validate_release(original),"variant":validate_release(changed)}
            ev.packages[turn]=changed
    variant=None
    if leaf=="E1":
        variant=partial(inject,issue=ISSUES["E1"])
        evidence["experiment_receipts"]=[r["receipt"] for r in engineering.experiment_intervals(ev.db)]
    raw=json.dumps(evidence,sort_keys=True,separators=(",",":")).encode()
    (ev.out/"fault-provenance.json").write_bytes(raw+b"\n")
    ev.tip=sha256(raw).hexdigest()
    ev.forecasts()
    ev.custody()
    ev.delivery(experiment_variant=variant)
    for trial in dispatch.TRIALS:
        ev.operations(trial)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("leaf",choices=ISSUES)
    for key in ("root","images","runtime","cases","out"):
        p.add_argument("--"+key,type=Path,required=True)
    measure(**vars(p.parse_args()))
