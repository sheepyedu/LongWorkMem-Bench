"""Launch the two authorized blind sessions only after the joint empirical freeze."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from .run_codex import ready,run


def pair(root, frozen):
    root=Path(root).resolve();config=json.loads(Path(frozen).read_bytes())
    ready(config)
    targets={task:root/task/"terra-01" for task in ("c10","c11")}
    if any(p.exists() for p in targets.values()):
        raise FileExistsError("one or more rollout directories already exist")
    with ThreadPoolExecutor(2) as pool:
        futures={task:pool.submit(run,task,path,config) for task,path in targets.items()}
        failures={}
        for task,f in futures.items():
            try:f.result()
            except Exception as exc:failures[task]=f"{type(exc).__name__}: {exc}"
    if failures:raise RuntimeError(f"native run failures: {failures}")
    return targets


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);p.add_argument("freeze",type=Path)
    a=p.parse_args();print(pair(a.root,a.freeze))
