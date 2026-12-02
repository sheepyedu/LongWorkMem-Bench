"""Replay every public engineering conformance program with the installed physical checker."""
import argparse
import importlib.util
from pathlib import Path

def run(root,subset):
    paths=sorted((root/"tests/contracts").glob("test_*.py"))
    if not paths:raise RuntimeError("No scenario programs found")
    total=0
    for path in paths:
        if subset and subset not in path.stem:continue
        spec=importlib.util.spec_from_file_location(path.stem,path)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        tests=sorted(k for k in vars(mod) if k.startswith("test_"))
        for name in tests:getattr(mod,name)();total+=1
        print(path.stem,len(tests))
    if not total:raise ValueError("No matching scenarios")
    print("Public flight scenarios passed:",total)
    return total

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--family",default="")
    args=p.parse_args();run(Path(__file__).resolve().parents[1],args.family)
