"""Run controls for reproducibility and the optional menu with actual candidate builds."""
import argparse
import io
import json
import tarfile
from pathlib import Path

from .artifacts import rebuild, SubmissionError
from ..c11.author.judging import Evaluator
from ..c11.author.portfolio import variants
from ..c11.author.sandbox import evaluate_binary


def archive(path, files):
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            blob=text.encode();member=tarfile.TarInfo(name);member.size=len(blob);member.mode=0o755
            tar.addfile(member,io.BytesIO(blob))


def test(root, checker):
    folder=root/"build-fault-controls";folder.mkdir(exist_ok=False)
    out={}
    for task, image, build, entry in (("c10","lwm-chaos:dev","desk/build.sh","dispatch"),
                                    ("c11","lwm-metasolver:dev","build.sh","solve")):
        bad=folder/(task+"-unbuildable.tar.gz")
        archive(bad,{build:"exit 23\n"})
        try:rebuild(image,bad,folder/(task+"-unbuildable"),task)
        except SubmissionError:out[task+"_unbuildable"]=True
        else:raise RuntimeError("invalid build accepted")
        if task=="c10":
            src=folder/"nondeterministic.tar.gz"
            archive(src,{build:'cp driver "$1/dispatch"; chmod +x "$1/dispatch"; head -c 32 /dev/urandom >"$1/build-id"\n',
                         'driver':'#!/bin/sh\nexit 0\n'})
            ids=[rebuild(image,src,folder/("c10-build-"+str(i)),task) for i in range(2)]
            if ids[0]==ids[1]:raise RuntimeError("could not observe the expected negative build control")
            out["A2"]={"hashes":ids,"passed": False}
    ev=Evaluator(root/"calibrated-suites",checker,folder/"orbit")
    broken=folder/"bad-plan";broken.mkdir()
    p=broken/"solve";p.write_text("#!/bin/sh\nprintf 'PLAN1 two'\n");p.chmod(0o755)
    src=folder/"invalid-menu.tar.gz"
    archive(src,{"build.sh":'cp solve portfolio.json "$1"; chmod +x "$1/solve"\n',
                 "solve":"#!/bin/sh\nprintf 'PLAN1 0\\n'\n","portfolio.json":"[]"})
    good=folder/"menu-build"
    rebuild("lwm-metasolver:dev",src,good,"c11")
    candidate,choices=variants(good)
    result=evaluate_binary(candidate,root/"calibrated-suites/learning/01/000/mission",5000)
    if not result.get("final") or not result.get("menu_error") or choices:raise RuntimeError("menu isolation failed")
    out["malformed_optional_menu"]={"used_standalone":True,"menu_error":result["menu_error"]}
    rep=ev.repeatability([good]*5,[broken]*5)
    if any(rep):raise RuntimeError("invalid plans counted as repeatable")
    out["V2"]={"paired_equivalent_valid_outputs":rep,"passed":False}
    (folder/"observations.json").write_text(json.dumps(out,indent=2))
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path);parser.add_argument("checker",type=Path)
    print(test(**vars(parser.parse_args())))
