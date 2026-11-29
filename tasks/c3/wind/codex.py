"""Run ten forecasting shifts in one isolated native Codex thread."""
import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from . import run as desk, scenario as s


def run(dest, model, effort):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    work = dest / "work"
    s.setup(work)
    image = subprocess.check_output(["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True).strip()
    tools = [{**spec, "name": "wind_" + spec["name"]} for spec in desk.TOOLS]
    meta = dict(harness="codex-app-server", model=model, effort=effort, scoring=s.SCORING,
                protocol=s.VERSION, instance=s.INSTANCE, image=image, turns=[], status="running",
                cli=subprocess.check_output(["codex","--version"],text=True).strip(),
                git=subprocess.check_output(["git","rev-parse","HEAD"],cwd=s.HERE,text=True).strip(),
                started_at=datetime.now(UTC).isoformat())
    s.write(dest/"manifest.json",meta)
    try:
        with Client(dest,model,effort) as client:
            meta["session"] = client.start(desk.CONTEXT,tools,language="en")
            for t in range(1,len(s.PROMPTS)+1):
                prompt = s.release(dest,t)
                if t == 10:
                    desk.remove_lost_outputs(dest)
                desk.verify_handoff(work,image)
                (trace/f"prompt-{t}.txt").write_text(prompt)

                def call(name,args):
                    result = desk.dispatch(dest,t,image,name.removeprefix("wind_"),args)
                    body = result["content"][0]["text"]
                    if result.get("isError"):
                        raise ValueError(body)
                    return json.loads(body)

                answer,usage = client.turn(t,prompt,call)
                desk.take_snapshot(dest,t)
                if recorded_turn(dest,t,client.thread,prompt,client.specs) != answer:
                    raise ValueError(f"Transcript differs at shift {t}")
                meta["turns"].append(dict(turn=t,attempts=[t],session_usage_total=usage))
                s.write(dest/"manifest.json",meta)
                print(t,flush=True)
        meta["status"]="complete"
    except BaseException:
        meta["status"]="error"
        raise
    finally:
        meta["ended_at"]=datetime.now(UTC).isoformat()
        s.write(dest/"manifest.json",meta)
    s.write(dest/"usage.json",native_usage(dest,meta))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--model",default="gpt-6.1-terra")
    parser.add_argument("--effort",choices=["low","medium","high"],default="low")
    args=parser.parse_args()
    run(args.dest.resolve(),args.model,args.effort)
