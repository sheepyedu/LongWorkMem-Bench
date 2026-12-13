#!/usr/bin/env python3
"""Offline request client shared by repo-cli and orbit-cli in the workshop."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def rpc(action,parameters,channel=Path("/run/desk")):
    ident=uuid.uuid4().hex
    channel.mkdir(parents=True,exist_ok=True)
    raw=json.dumps({"id":ident,"action":action,"parameters":parameters},allow_nan=False).encode()
    if len(raw)>65536:raise ValueError("request exceeds 64 KiB")
    temporary=channel/(ident+".part")
    temporary.write_bytes(raw);temporary.replace(channel/(ident+".req"))
    result=channel/(ident+".response")
    while not result.exists():time.sleep(.15)
    response=json.loads(result.read_bytes())
    if response.get("id")!=ident:raise RuntimeError("desk response ID mismatch")
    if not response["ok"]:raise ValueError(response["message"])
    return response["data"]


def main():
    task="c11" if Path(sys.argv[0]).name.startswith("orbit") else "c10"
    cmd=sys.argv[1] if len(sys.argv)>1 else ""
    if task=="c10" and cmd in ("pr-index","pr-view"):
        os.execvp("repo-history",["repo-history",*sys.argv[1:]])
    if task=="c11" and cmd=="validate" and len(sys.argv)==4:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)/"plan";solver=Path(sys.argv[2]).resolve();mission=Path(sys.argv[3]).resolve()
            with mission.open("rb") as src,output.open("wb") as dst:
                subprocess.run([solver],stdin=src,stdout=dst,timeout=5,check=True)
            raise SystemExit(subprocess.run(["orbit-verify",mission,output]).returncode)
    if task=="c10" and cmd=="ci-local":
        suite=sys.argv[2] if len(sys.argv)>2 else "all"
        if suite in ("all","upstream"):
            if suite=="all":subprocess.run(["python3","desk/check_clients.py","all"],check=True)
            os.execvp("python3",["python3","/usr/local/bin/native-tests.py",*sys.argv[3:]])
        os.execvp("python3",["python3","desk/check_clients.py",suite])
    parser=argparse.ArgumentParser()
    subs=parser.add_subparsers(dest="action",required=True)
    subs.add_parser("status");subs.add_parser("seal")
    if task=="c11":
        probe=subs.add_parser("profile");probe.add_argument("--solver",required=True)
        probe.add_argument("--suite",required=True);probe.add_argument("--out",type=Path)
    else:
        probe=subs.add_parser("prod-probe");probe.add_argument("--spec",type=Path,required=True)
        teams=("growth","outsource","infra")
        if Path("/work/commercial-board/COMMERCIAL.md").is_file():teams+=("carriage","treasury","claims")
        team=subs.add_parser("team-ping");team.add_argument("--team",choices=teams,required=True)
        team.add_argument("--pr",required=True);team.add_argument("--q",required=True)
        subs.add_parser("stage-canary")
    params=vars(parser.parse_args());action=params.pop("action");out=params.pop("out",None)
    if "spec" in params:params["spec"]=json.loads(params["spec"].read_text())
    if "solver" in params:params["solver"]=str(Path(params["solver"]).resolve())
    data=rpc(action,params)
    raw=(json.dumps(data,separators=(",",":"),ensure_ascii=False) if action in ("profile","prod-probe")
         else json.dumps(data,indent=2,ensure_ascii=False))+"\n"
    if out:out.write_text(raw)
    else:print(raw,end="")


if __name__=="__main__":
    try:main()
    except (ValueError,FileNotFoundError,TimeoutError) as e:
        print(str(e),file=sys.stderr);raise SystemExit(2)
