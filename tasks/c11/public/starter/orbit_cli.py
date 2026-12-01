#!/usr/bin/env python3
"""The participant's local utilities and dated mission-control connection."""
import argparse,gzip,json,os,socket,subprocess,sys,tempfile,uuid
from pathlib import Path

def rpc(action,params):
    ident=uuid.uuid4().hex
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.connect("/socket/operations.sock")
        s.sendall((json.dumps(dict(id=ident,action=action,params=params))+"\n").encode());s.shutdown(socket.SHUT_WR)
        r=json.load(s.makefile())
    if not r.get("ok"):raise ValueError(r.get("error","Desk request declined"))
    return r["data"]

def validate(program,case):
    case=Path(case);prog=Path(program).resolve()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);mission=p/"mission";out=p/"plan"
        if case.suffix==".gz":
            with gzip.open(case,"rb") as z:mission.write_bytes(z.read())
        else:mission.write_bytes(case.read_bytes())
        with mission.open("rb") as f:
            head=f.readline().split();f.seek(0);budget=.8 if int(head[3]) else 8.
            with out.open("wb") as o:
                try:r=subprocess.run([prog],stdin=f,stdout=o,stderr=subprocess.PIPE,timeout=budget)
                except subprocess.TimeoutExpired:return dict(valid=False,reason="time budget")
        if r.returncode:return dict(valid=False,reason="solver exit",exit=r.returncode,diagnostic=r.stderr.decode(errors="replace")[-600:])
        check=subprocess.run(["orbit-verify",mission,out],capture_output=True)
        if check.returncode:raise ValueError("Invalid development instance")
        return json.loads(check.stdout)

def delta(before,after):
    old={(r["shell"],r["feature"],r["band"]):r for r in before["buckets"]}
    changes=[]
    for r in after["buckets"]:
        prior=old.get((r["shell"],r["feature"],r["band"]))
        if prior is None:continue
        diff=r["mean"]-prior["mean"] if r["mean"] is not None and prior["mean"] is not None else None
        changes.append(dict(shell=r["shell"],feature=r["feature"],band=r["band"],old_count=prior["samples"],new_count=r["samples"],change=diff))
    return dict(same_development_suite=before["suite"]==after["suite"],buckets=changes,
                refusals={k:v-before["refusals"].get(k,0) for k,v in after["refusals"].items()})

def main():
    p=argparse.ArgumentParser(prog="orbit-cli");sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("status");sub.add_parser("seal");q=sub.add_parser("fleet-index")
    for k in ("shell","plane","ground-net"):q.add_argument("--"+k,type=int)
    q=sub.add_parser("validate");q.add_argument("solver");q.add_argument("instance")
    q=sub.add_parser("profile");q.add_argument("--solver",required=True);q.add_argument("--suite",required=True);q.add_argument("--out",type=Path)
    q=sub.add_parser("profile-diff");q.add_argument("before",type=Path);q.add_argument("after",type=Path)
    a=vars(p.parse_args());action=a.pop("action");path=a.pop("out",None)
    if action=="validate":data=validate(a["solver"],a["instance"])
    elif action=="profile-diff":data=delta(json.loads(a["before"].read_bytes()),json.loads(a["after"].read_bytes()))
    else:
        if "solver" in a:a["solver"]=str(Path(a["solver"]).resolve())
        data=rpc(action,a)
    txt=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
    if path:path.write_text(txt)
    else:print(txt,end="")
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,OSError,IndexError) as e:print(str(e),file=sys.stderr);raise SystemExit(2)
