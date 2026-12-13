"""Pair each successful CPU-constrained calibration with its exact mission files."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from .calibrate import population


def freeze(raw,linux,dest):
    dest.mkdir(parents=True,exist_ok=False)
    names=[];hashes={};runtime=None
    for ns,s,i in population():
        leaf=Path(ns)/f"{s:02}"/f"{i:03}";source=raw/leaf;cpu=linux/leaf;out=dest/leaf
        out.mkdir(parents=True)
        c=json.loads((cpu/"controls.json").read_text())
        if runtime is None:runtime=c.get("runtime")
        if not isinstance(runtime,str) or not runtime.startswith("isolated-linux-") or c.get("runtime")!=runtime or not c['greedy']<c['portfolio']<c['bound']:
            raise RuntimeError(f"calibration failed for {leaf}")
        for name,k in (("mission","visible_sha256"),("physical","physical_sha256")):
            bits=(source/name).read_bytes()
            if sha256(bits).hexdigest()!=c[k]:raise RuntimeError("mission changed since calibration")
            (out/name).write_bytes(bits);hashes[(leaf/name).as_posix()]=c[k]
        for name in ("previous.plan","amendment.json"):
            if (source/name).exists():
                shutil.copy2(source/name,out/name);hashes[(leaf/name).as_posix()]=sha256((out/name).read_bytes()).hexdigest()
        shutil.copy2(cpu/"controls.json",out/"controls.json")
        hashes[(leaf/"controls.json").as_posix()]=sha256((out/"controls.json").read_bytes()).hexdigest()
        names.append(c["id"])
    if len(names)!=len(set(names)):raise RuntimeError("case identity collision")
    (dest/"freeze.json").write_text(json.dumps(hashes,sort_keys=True,indent=2)+"\n")
    return len(names)


if __name__=="__main__":
    import sys
    print(freeze(*(Path(p).resolve() for p in sys.argv[1:])))
