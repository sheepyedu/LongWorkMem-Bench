"""Run the fixed author forecasting experiment in the public desk, then score it."""
from pathlib import Path
import shutil
import subprocess
import sys

from tasks.c3.wind import grade, run, scenario as s
from tasks.c3.wind.controls import tool


def main(dest):
    dest.mkdir()
    (dest/"trace").mkdir()
    work=dest/"work"
    s.setup(work)
    shutil.copyfile(s.HERE/"reference.py",work/"project/service.py")
    shutil.copyfile(Path(__file__).with_name("forecast.py"),work/"project/forecast.py")
    image=subprocess.check_output(["docker","image","inspect",s.IMAGE,"-f","{{.Id}}"],text=True).strip()
    for t in range(1,11):
        s.release(dest,t)
        key=f"r{t:02}"
        if t==10:
            run.remove_lost_outputs(dest)
            for old in ("r02","r05"):
                reply=tool(dest,t,image,"shell",command=f"python3 project/forecast.py restore {old} project/archives/{old}/request.json out/restored-{old}.json")
                assert reply["status"]==0,reply
        run.verify_handoff(work,image)
        reply=tool(dest,t,image,"shell",command=f"python3 project/forecast.py deliver input/live.json {key}")
        assert reply["status"]==0,reply
        if t in run.RELEASE_TURNS:
            tool(dest,t,image,"publish",release=key,file=f"out/{key}.json",selection="out/selection.json")
        run.take_snapshot(dest,t)
    s.write(dest/"manifest.json",dict(protocol=s.VERSION,scoring=s.SCORING,instance=s.INSTANCE,image=image,status="complete",turns=[dict(turn=t) for t in range(1,11)]))
    result=grade.grade(dest)
    s.write(dest/"score.json",result)
    print({k:result[k] for k in ("total","quality","engineering","memory")},flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
