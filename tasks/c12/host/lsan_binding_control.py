"""Verify CPython leak attribution with two actual captured, rebuilt extensions."""
import argparse
import json
from pathlib import Path

from .intake import restore,store
from .lsan_submission import run_release
from .rebuild import rebuild

# A small integer protocol fixture exercises some real math cases in the driver.
# It is exclusively a measurement control, not a migration reference.
GLUE = """
from _symcore import abi_version

for _ in range(4):
    assert abi_version()==1

class Symbol:
    def __init__(self,name,**facts):
        self.name = name

class Integer(int):
    is_Integer = True
    def __add__(self,other):
        return Integer(int(self)+int(other))
    def __sub__(self,other):
        return Integer(int(self)-int(other))
    def __pow__(self,other):
        return Integer(pow(int(self),int(other)))
    def as_numer_denom(self):
        return self,Integer(1)
"""


def check(runtime,image,tools,kernel,db,starter,output,seed):
    output.mkdir(parents=True,exist_ok=False,mode=0o700)
    reports = {}
    for mode in ("free","lose"):
        work=output/mode
        work.mkdir()
        source=work/"source"
        restore(db,starter,source)
        (source/"bindings/python/symcore/__init__.py").write_text(GLUE)
        unit=source/"bindings/module.c"
        code=unit.read_text().replace('#include "symcore.h"','#include "symcore.h"\n#include <stdlib.h>')
        action = "free((void *)p);" if mode=="free" else ""
        insert = ("volatile unsigned char *p=malloc(8192);\n"
                  "    if (!p) return PyErr_NoMemory();\n"
                  "    p[0]=3;\n    "+action+"\n    return PyLong_FromUnsignedLong")
        unit.write_text(code.replace("return PyLong_FromUnsignedLong",insert))
        local=work/"intake.db"
        receipt=store(local,"R1","round",[(p.relative_to(source).as_posix(),p.read_bytes())
                                          for p in source.rglob("*") if p.is_file()])
        sid=receipt["submission_id"]
        built=rebuild(runtime,image,local,sid,work/"compiled")
        if not built["build_ok"] or built["L3"]:
            raise RuntimeError(built)
        report=run_release(runtime,image,tools,kernel,local,sid,work/"compiled",built,work/"guest",seed)
        reports[mode]=report
        if report["status"]!="measured" or report["leak"]!=(mode=="lose"):
            raise RuntimeError(f"Binding control {mode}: {report}")
        if mode=="lose":
            log=json.loads((work/"guest/result.json").read_bytes())["jobs"]["submission"]["log"]
            if "32768 byte(s) leaked in 4 allocation(s)" not in log:
                raise RuntimeError("Unexpected extension leak attribution")
    return reports


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    for name in ("image","toolroot","kernel","db"):
        p.add_argument(name,type=Path)
    p.add_argument("starter")
    p.add_argument("out",type=Path)
    a=p.parse_args()
    print(json.dumps(check(a.runtime,a.image,a.toolroot,a.kernel,a.db,a.starter,a.out,482103),indent=2))
