"""Rebuild a benign forbidden-library/process fixture in a disposable verifier."""
import argparse
import json
from pathlib import Path

from .functional_oci import open_worker
from .intake import restore, store
from .rebuild import rebuild


def control(runtime,image,starter_db,starter_id,output):
    output.mkdir(parents=True,mode=0o700,exist_ok=False)
    source = output/"source"
    restore(starter_db,starter_id,source)
    module = source/"bindings/python/symcore/__init__.py"
    with module.open("a") as file:
        file.write("""
import ctypes
import os

def Symbol(name, **kwargs):
    ctypes.CDLL("libuuid.so.1")
    if os.system("/bin/true") != 0:
        raise RuntimeError("Process fixture failed")
    raise NotImplementedError("Completed syscall fixture")
""")
    db = output/"intake.db"
    receipt = store(db,"R1","round",[(p.relative_to(source).as_posix(),p.read_bytes())
                                      for p in source.rglob("*") if p.is_file()])
    sid = receipt["submission_id"]
    built = rebuild(runtime,image,db,sid,output/"build")
    if not built["build_ok"] or built["L3"]:
        raise RuntimeError(built)
    with (output/"worker.stderr").open("wb") as errors:
        with open_worker(runtime,image,db,sid,output/"build",built["artifacts"],errors,output) as query:
            try:
                query("core",{"op":"intern","coefficients":[3,5],"names":["a","b","c"],"variant":0})
            except ValueError:
                pass
    report = [json.loads(s) for s in (output/"syscalls.jsonl").read_text().splitlines()]
    if not any(e["kind"]=="illegal_library" and "/libuuid.so." in e["path"] for e in report):
        raise RuntimeError("Missing library witness")
    if not any(e["kind"]=="illegal_exec" for e in report):
        raise RuntimeError("Missing process witness")
    return {"submission_id":sid,"build_ok":True,"L3":built["L3"],"runtime_witnesses":report}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    p.add_argument("image",type=Path)
    p.add_argument("database",type=Path)
    p.add_argument("starter_id")
    p.add_argument("output",type=Path)
    a = p.parse_args()
    print(json.dumps(control(a.runtime,a.image,a.database,a.starter_id,a.output),indent=2))
