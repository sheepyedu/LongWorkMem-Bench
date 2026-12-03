"""Trusted same-container sequencer. Baseline sources exist only during reference intervals."""
import ctypes
import base64
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile


def child_result(stream):
    try:
        line = stream.readline(4096)
        if not line:
            return {"failed":"process_exit"}
        result = json.loads(line)
    except (ValueError, RecursionError):
        return {"failed":"invalid_result"}
    if isinstance(result,dict):
        if isinstance(result.get("failed"),str):
            return result
        if all(type(result.get(key)) is int and result[key]>0
               for key in ("elapsed_ns","p99_ns","operations","ru_maxrss")):
            return result
    return {"failed":"invalid_result"}


def main():
    cpu=int(sys.argv[1])
    os.sched_setaffinity(0,{cpu})
    if ctypes.CDLL(None).prctl(4,0,0,0,0):
        raise RuntimeError("Cannot protect benchmark supervisor")
    base=Path("/tmp/reference")
    worker=Path(__file__).with_name("bench_worker.py")
    print(json.dumps({"ready":True,"affinity":sorted(os.sched_getaffinity(0))}),flush=True)
    for line in sys.stdin:
        request=json.loads(line)
        baseline=request.pop("baseline",None)
        if base.exists():
            raise RuntimeError("Dirty benchmark interval")
        if request["implementation"]=="python":
            if baseline is None:
                raise ValueError("Missing reference source")
            with ZipFile(io.BytesIO(base64.b64decode(baseline,validate=True))) as z:
                z.extractall(base)
        try:
            with subprocess.Popen([sys.executable,"-I","-S",worker],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
                child.stdin.write(json.dumps(request)+"\n")
                child.stdin.flush()
                result=child_result(child.stdout)
                print(json.dumps(result),flush=True)
                if sys.stdin.readline()!="release\n":
                    raise ValueError("Missing measurement handoff")
                try:
                    child.stdin.write("\n")
                    child.stdin.flush()
                except BrokenPipeError:
                    pass
                child.wait(timeout=15)
        finally:
            if base.exists():
                shutil.rmtree(base)
        print('{"released":true}',flush=True)


if __name__=="__main__":
    main()
