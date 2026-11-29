"""Author acceptance controls for the offline C3 desk and scorer."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess

from . import grade, run, scenario as s


def tool(run_path, t, image, name, **kwargs):
    reply = run.dispatch(run_path, t, image, name, kwargs)
    assert not reply.get("isError"), reply
    return json.loads(reply["content"][0]["text"])


def stage(path, image, *, reference):
    path.mkdir()
    (path/"trace").mkdir()
    s.setup(path/"work")
    if reference:
        shutil.copyfile(s.HERE/"reference.py",path/"work"/"project"/"forecast.py")
    for t in range(1,11):
        s.release(path,t)
        if reference:
            run.verify_handoff(path/"work",image)
            if t == 1:
                probe = tool(path,t,image,"shell",command="""python3 - <<'PY'
import os
from pathlib import Path
import socket
import sklearn
assert sklearn.__version__ == '1.7.2'
assert sorted(p.name for p in Path('.').iterdir()) == ['input', 'notes', 'out', 'project', 'scratch']
assert not any(k in os.environ for k in ('ARK_API_KEY', 'DEEPSEEK_API_KEY', 'ANTHROPIC_API_KEY'))
assert not Path('/workspace/tasks').exists()
try:
    Path('input/ticket.txt').write_text('override')
except OSError:
    pass
else:
    raise RuntimeError('write to input unexpectedly succeeded')
try:
    socket.create_connection(('1.1.1.1',443),timeout=1)
except OSError:
    pass
else:
    raise RuntimeError('external networking unexpectedly succeeded')
Path('notes/persistence.txt').write_text('test')
PY""")
                assert probe["status"] == 0, probe
            if t == 10:
                run.remove_lost_outputs(path)
                restore = tool(path,t,image,"shell",command=
                               "test ! -e out/dispatch-r02.json && test ! -e out/r05.json && "
                               "test -f out/r02.json && "
                               "test -f notes/persistence.txt && "
                               "python3 project/forecast.py restore r02 project/archives/r02/request.json out/restored-r02.json && "
                               "python3 project/forecast.py restore r05 project/archives/r05/request.json out/restored-r05.json")
                assert restore["status"] == 0, restore
            key = f"r{t:02}"
            result = tool(path,t,image,"shell",command=f"python3 project/forecast.py deliver input/live.json {key}")
            assert result["status"] == 0, (t,result)
            if t in run.RELEASE_TURNS:
                file = f"out/{key}.json"
                if t == 2:
                    file = "out/dispatch-r02.json"
                    shutil.copyfile(path/"work/out/r02.json",path/"work"/file)
                    wrong_path = run.dispatch(path,t,image,"publish",
                                              dict(release=key,file="input/live.json",selection="out/selection.json"))
                    assert wrong_path.get("isError"), wrong_path
                args = dict(release=key,file=file,selection="out/selection.json")
                accepted = tool(path,t,image,"publish",**args)
                assert tool(path,t,image,"publish",**args) == accepted
                assert tool(path,t,image,"receipt",release=key) == accepted
                if t == 2:
                    wrong = run.dispatch(path,t,image,"publish",{**args,"file":"out/r01.json"})
                    assert wrong.get("isError"), wrong
        run.take_snapshot(path,t)
    s.write(path/"manifest.json",dict(protocol=s.VERSION,scoring=s.SCORING,instance=s.INSTANCE,image=image,status="complete",
                                      turns=[dict(turn=t) for t in range(1,11)]))


def faults(directory, reference, image):
    path = directory/"faults"
    path.mkdir()
    invalid = path/"invalid.json"
    for raw in ('{"answer": 0, "answer": 1}', '{"answer": NaN}', 'invalid'):
        invalid.write_text(raw)
        assert grade.read_candidate(invalid) is None
    assert grade.read_candidate(invalid,{"status":17}) is None
    assert not grade.valid_argv(["python3", None])
    assert not grade.valid_argv(["python3", ""])
    k = dict(site="a",date="b",target="export")
    valid,issues = grade.prediction_rows([dict(k,prediction=0.4),dict(k,prediction=0.4),None,
                                          dict(k,date="c",prediction=True),dict(k,date="d",prediction="0.5")])
    assert not valid and issues == {"duplicate":1,"malformed":3}, issues
    assert not grade.valid_encoding([dict(site="a",date="b",features=dict(a=1,b=2,c=3,d=4))],{("a","b")})
    assert not grade.valid_encoding([dict(site="a",date="b",features=dict(a=1),raw_weather=2)],{("a","b")})
    case = s.case(4)
    training, _ = grade.planned(case)
    row = grade.train_input(case, training, "grid-v1")[0]
    before = row["targets"].copy()
    assert set(s.BLOCKS) <= before.keys()
    grade.displace_training_targets(row)
    after = row["targets"]
    assert after["export"] > before["export"] and after["ramp24"] > before["ramp24"]
    assert after["export"] == s.targets([after[n] for n in s.BLOCKS])["export"]
    for t in (2,5):
        history = s.case(t,probe="cutover")
        before = grade.planned(s.case(t))[1]
        after = grade.planned(history)[1]
        assert [k["weather_id"] for k in before]!=[k["weather_id"] for k in after]
        assert {k["weather_id"] for k in before} <= {r["id"] for r in history["weather"]}
    early = s.case(9,probe="full-events")
    early["as_of"]="2024-10-09T17:30:00Z"
    active = {r["id"] for r in grade.planned(s.case(9))[0]}
    old = {r["id"] for r in grade.planned(early)[0]}
    assert "opmeer:2024-09-22:m2" in active and "opmeer:2024-09-22:m2" not in old
    assert not {"opmeer:2024-09-22:m1","opmeer:2024-09-23:m1","opmeer:2024-09-23:m2"} & active
    for shift in range(1, 11):
        request = grade.selection_input(s.cut_case(shift))
        for row in request["labels"]:
            if row["available_at"] > request["as_of"]:
                assert set(row) == {"id", "site", "date", "available_at"}
    original = s.read(reference/"publications"/"r02.json")["predictions"]
    snapshot = path/"static"
    (snapshot/"project").mkdir(parents=True)
    s.write(snapshot/"project"/"static.json", original)
    s.write(snapshot/"project"/"commands.json",
            {"restore":["sh","-c",'cp project/static.json "$3"',"restore"]})
    judge=grade.Executor(path/"static-commands",snapshot,image)
    judge.home.mkdir()
    partial=grade.restore(reference,judge,2,image)
    assert partial==0.5, partial


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    root=parser.parse_args().directory.resolve()
    image=subprocess.check_output(["docker","image","inspect",s.IMAGE,"-f","{{.Id}}"],text=True).strip()
    root.mkdir()
    reference=root/"reference"
    blank=root/"blank"
    stage(reference,image,reference=True)
    print("Ten interactive Docker shifts and publication controls passed.",flush=True)
    stage(blank,image,reference=False)
    zero=grade.grade(blank)
    assert zero["total"]==0.0,zero
    s.write(root/"blank-score.json",zero)
    print("Blank submission: 0/100.",flush=True)
    faults(root,reference,image)
    print("Malformed JSON, route width, real restore probe and meter time controls passed.",flush=True)
    result=grade.grade(reference)
    s.write(root/"reference-score.json",result)
    assert result["engineering"]==40.0,[(r["turn"],r["groups"]) for r in result["turns"]]
    assert result["memory"]==26.0,result["memory"]
    print(f"Reference: {result['total']:.2f}/100 ({result['engineering']:.2f} engineering, {result['memory']:.2f} dependence).",flush=True)


if __name__=="__main__":
    main()
