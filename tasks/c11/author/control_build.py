"""Build genuine independent controls using only the reference program and the released desk."""
from pathlib import Path
import shutil
import subprocess
from .release import deliver
from .compile_notices import compile_notices

TASK=Path(__file__).resolve().parents[1]


def build(root,image="lwm-metasolver:dev"):
    root=Path(root).resolve();root.mkdir(exist_ok=False,parents=True)
    compute=root/"dispatch"
    subprocess.run(["docker","run","--rm","--network","none","--cap-drop","ALL","--entrypoint","sh",
                    "--user","0","-v",f"{TASK}:/src:ro","-v",f"{root}:/out",image,
                    "-ec","g++ -std=c++17 -O2 -fno-omit-frame-pointer /src/author/dispatch.cpp -o /out/dispatch"],check=True)
    for stage in range(1,6):
        workspace=root/"released";deliver(workspace,stage)
        for mode in ("greedy","portfolio"):
            dest=root/mode/f"r{stage}";dest.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(compute,dest/"dispatch");(dest/"dispatch").chmod(0o755)
            terms=compile_notices(workspace)
            (dest/"terms").write_text("".join(" ".join(map(str,t))+"\n" for t in terms))
            script=dest/"solve"
            script.write_text(f'#!/bin/sh\nexport ORBIT_TERMS=/release/terms\nexec /release/dispatch {mode}\n')
            script.chmod(0o755)


if __name__=="__main__":
    import sys
    build(Path(sys.argv[1]))
