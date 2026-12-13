"""Clean-seat shim. Its stdout carries untrusted results to an external clock."""

from contextlib import redirect_stdout
import importlib
import json
import math
from pathlib import Path
import sys


def transport_value(value,depth=0):
    if depth>32:
        return None
    if value is None or isinstance(value,(str,bool,int)):
        return value
    if isinstance(value,float):
        return value if math.isfinite(value) else None
    if isinstance(value,dict):
        return {str(k):transport_value(v,depth+1) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [transport_value(v,depth+1) for v in value]
    # Numerical arrays and scalar types can use their standard Python shape.
    convert=getattr(value,"tolist",None)
    return transport_value(convert(),depth+1) if callable(convert) else None


def reply(value):
    try:
        line=json.dumps(value,allow_nan=False,separators=(",",":"))
    except (ValueError,TypeError,OverflowError):
        line=json.dumps(transport_value(value),allow_nan=False,separators=(",",":"))
    sys.stdout.write(line+"\n")
    sys.stdout.flush()


def main():
    sys.path.insert(0, "/work")
    with redirect_stdout(sys.stderr):
        agent = importlib.import_module("plant_agent")
    controller = None
    reply({"ready":True})
    for line in sys.stdin:
        sequence=None
        try:
            req = json.loads(line)
            sequence=req.get("sequence")
            with redirect_stdout(sys.stderr):
                if req["op"]=="prepare_controller":
                    controller=agent.Controller()
                    value=True
                elif req["op"]=="step":
                    if controller is None:
                        controller=agent.Controller()
                    value = controller.step(req["obs"],req["meta"],req["context"])
                elif req["op"]=="predict":
                    value = agent.predict(req["meta"],req["history"],req["plan"])
                elif req["op"]=="audit":
                    value = agent.audit_replay(str(Path("/work/history")),req["incident"])
                else:
                    raise ValueError("unsupported policy operation")
            reply({"sequence":sequence,"value":value})
        except Exception as exc:
            reply({"sequence":sequence,"failed":type(exc).__name__})


if __name__=="__main__":
    main()
