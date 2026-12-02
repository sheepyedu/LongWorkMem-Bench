"""Fault injection against the actual worker protocol and verifier, without a model call."""
import base64
import json
from pathlib import Path
import tempfile
import sys
from .sandbox import evaluate_binary
from .profile.probe import validate


def checks(root,case,verifier):
    programs={
        "white-space":"#!/bin/sh\nprintf ' \\tPLAN1\\r\\n0 \\r\\n'\n",
        "bad-count":"#!/bin/sh\nprintf 'PLAN1 nope'\n",
        "duplicate":"#!/bin/sh\nprintf 'PLAN1 2 0 0'\n",
        "wrong-encoding":"#!/bin/sh\nprintf '\\377\\376'\n",
        "early-exit":"#!/bin/sh\nexit 17\n",
        "no-exec-format":"not an executable format",
        "late-write":"#!/bin/sh\nsleep .7; echo 'PLAN1 0' >\"$ORBIT_INCUMBENT\"\n",
        "on-time-checkpoint":"#!/bin/sh\necho 'PLAN1 0' >\"$ORBIT_INCUMBENT\"; sleep 1\n",
    }
    root.mkdir(parents=True,exist_ok=False);rows=[]
    for name,body in programs.items():
        path=root/name;path.mkdir();f=path/"solve";f.write_text(body);f.chmod(0o755)
        receipt=evaluate_binary(path,case/"mission",500)
        data=base64.b64decode(receipt["final"]) if receipt.get("final") else None
        result=validate(verifier,case/"physical",data,path)
        correct=name in ("white-space","on-time-checkpoint")
        if result['valid']!=correct:raise RuntimeError((name,result,receipt))
        rows.append(dict(case=name,expected_valid=correct,observed=result,exit=receipt.get("exit"),
                         timeout=receipt.get("timeout"),launch_error=receipt.get("launch_error")))
    (root/"receipts.json").write_text(json.dumps(rows,indent=2));return rows


if __name__=="__main__":print(checks(*(Path(x).resolve() for x in sys.argv[1:])))
