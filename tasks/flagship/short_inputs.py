"""Create participant-safe predecessor source, then prove each clean C11 package matches."""
import argparse
import json
import shutil
import tarfile
import tempfile
from pathlib import Path
from .artifacts import rebuild,sha,tree_hash
from ..c11.author.release import deliver
from ..c11.author.compile_notices import compile_notices


def make(exp):
    exp=Path(exp).resolve();out=exp/"short-inputs";out.mkdir(exist_ok=True)
    task=Path(__file__).resolve().parents[1]/"c11"
    rows={"c10":[],"c11":[]}
    with tempfile.TemporaryDirectory() as t:
        released=Path(t)/"desk"
        for stage in range(1,5):
            clearing=exp/f"final-C10-controls/source-r{stage}.tar.gz"
            rows["c10"].append({"source":str(clearing),"sha256":sha(clearing)})
            deliver(released,stage)
            with tempfile.TemporaryDirectory() as tmp:
                work=Path(tmp);(work/"src").mkdir();(work/"sdk").mkdir()
                shutil.copyfile(task/"author/dispatch.cpp",work/"src/dispatch.cpp")
                shutil.copyfile(task/"sdk/mission.hpp",work/"sdk/mission.hpp")
                values=compile_notices(released)
                (work/"terms").write_text("".join(" ".join(map(str,v))+"\n" for v in values))
                (work/"launcher").write_text('#!/bin/sh\nexport ORBIT_TERMS=/release/terms\nexec /release/dispatch portfolio\n')
                (work/"build.sh").write_text('set -eu\nmkdir -p "$1"\ng++ -std=c++17 -O2 -fno-omit-frame-pointer src/dispatch.cpp -o "$1/dispatch"\ncp terms "$1"\ninstall -m 755 launcher "$1/solve"\n')
                source=out/f"orbit-r{stage}.tar.gz"
                with tarfile.open(source,"w:gz") as tar:
                    for entry in sorted(work.iterdir()):tar.add(entry,arcname=entry.name)
            digest=rebuild("lwm-metasolver:dev",source,out/f"rebuild-{stage}","c11")
            expected=tree_hash(exp/f"c11-portfolio-release/portfolio/r{stage}")
            if digest!=expected:raise RuntimeError(f"short predecessor {stage} differs from accepted executable")
            rows["c11"].append({"source":str(source),"sha256":sha(source)})
    for name,records in rows.items():
        (out/(name+".json")).write_text(json.dumps(records,indent=2))
    return rows


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("exp",type=Path)
    print(make(p.parse_args().exp))
