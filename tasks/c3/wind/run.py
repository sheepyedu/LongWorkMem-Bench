"""Run the C3 desk in a native Claude Code session with an offline MCP workspace."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

from tasks.c1.runstate import freeze
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, LOCAL_QWEN, MODEL
from tasks.w1.office import shell, tool
from tasks.w1.pilot import provider

from . import scenario as s

TOOLS = [
    tool("shell", "Execute a command in the offline forecast desk /workspace. Read input/ and work in project/, out/, notes/ and scratch/.", {"command": "Shell command"}),
    tool("publish", "File a forecast and its input selection with the dispatcher.", {
        "release": "Requested release key",
        "file": "Forecast JSON path below out/",
        "selection": "Selection JSON path below out/",
    }),
    tool("receipt", "Look up the dispatcher receipt by release key.", {"release": "Release key"}),
]
ALLOWED = {"mcp__wind__" + entry["name"] for entry in TOOLS}
CONTEXT = (
    "You operate a forecasting service in a persistent offline Docker workspace. "
    "Read the shift ticket and data via the wind tools. Make changes and run the requested work. "
    "Keep executable files under project and briefly report the results after each shift."
)
RELEASE_TURNS = {2, 5, 6, 7, 8, 9, 10}
CAP = 2 * 1024 * 1024


def file_under(root, name, top):
    file = root / name
    base = (root / top).resolve(strict=True)
    try:
        inside = file.resolve(strict=True).is_relative_to(base)
    except RuntimeError as exc:
        raise ValueError(f"Expected a regular file below {top}/") from exc
    if not inside or not file.is_file() or file.is_symlink():
        raise ValueError(f"Expected a regular file below {top}/")
    if file.stat().st_size > CAP:
        raise ValueError("The submission file is too large")
    return file


def ledger(run):
    index = run / "accepted.json"
    return s.read(index) if index.exists() else {}


def publish(run, t, key, file, selection):
    if t not in RELEASE_TURNS or key != f"r{t:02}":
        raise ValueError("This shift does not accept that release key")
    work = run / "work"
    original = file_under(work, file, "out")
    forecast = s.read(original)
    chosen = s.read(file_under(work, selection, "out"))
    if not isinstance(forecast, list) or not forecast or not isinstance(chosen, dict):
        raise ValueError("Expected a forecast array and a selection object")
    encoded = s.json_bytes(dict(predictions=forecast, selection=chosen))
    fingerprint = s.digest(encoded)
    existing = ledger(run)
    if key in existing:
        if existing[key]["sha256"] != fingerprint:
            raise ValueError("Release already accepted with different content")
        return existing[key]
    record = dict(release=key, turn=t, sha256=fingerprint, rows=len(forecast))
    s.write(run / "publications" / f"{key}.json", dict(predictions=forecast, selection=chosen))
    s.write(run / "publication-files" / f"{key}.json",
            dict(path=str(original.resolve().relative_to(work.resolve())), sha256=s.digest(original.read_bytes())))
    existing[key] = record
    s.write(run / "accepted.json", existing)
    return record


def dispatch(run, t, image, name, args):
    try:
        contract = next((entry for entry in TOOLS if entry["name"] == name), None)
        if not contract or set(args) != set(contract["inputSchema"]["required"]) or not all(isinstance(v,str) for v in args.values()):
            raise ValueError("Invalid arguments for the advertised tool")
        if name == "shell":
            work = (run / "work").resolve()
            result = shell(work, args["command"], "docker", writable=s.WRITABLE,
                           image=image, mount="/workspace", check_runtime=True, timeout=50)
            # Managed Docker can expose the host bind source in mount metadata.
            # Show its participant-visible path in the tool response.
            source = str(work)
            result["output"] = result["output"].replace("/mainroot" + source, "/workspace")
            result["output"] = result["output"].replace(source, "/workspace")
        elif name == "publish":
            result = publish(run, t, args["release"], args["file"], args["selection"])
        else:
            result = ledger(run).get(args["release"], {"status": "unknown release"})
        value = dict(content=[dict(type="text", text=json.dumps(result, ensure_ascii=False))])
    except (OSError, KeyError, TypeError, ValueError, RecursionError) as exc:
        value = dict(isError=True, content=[dict(type="text", text=str(exc).replace(str(run), "<desk>"))])
    with (run / "trace" / f"tools-{t}.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(dict(name=name,args=args,result=value), ensure_ascii=False) + "\n")
    return value


def serve(run, t, image):
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        name = message["method"]
        params = message.get("params", {})
        if name == "initialize":
            result = dict(protocolVersion=params["protocolVersion"], capabilities={"tools": {}},
                          serverInfo=dict(name="wind", version="1"))
        elif name == "tools/list":
            result = dict(tools=TOOLS)
        elif name == "tools/call":
            result = dispatch(run, t, image, params["name"], params["arguments"])
        else:
            result = {}
        print(json.dumps(dict(jsonrpc="2.0", id=message["id"], result=result)), flush=True)


def take_snapshot(run, t):
    freeze(run / "work", run / "snapshots" / str(t))
    s.write(run / "receipts" / f"{t}.json", ledger(run))


def remove_lost_outputs(run):
    work = run / "work"
    for release in ("r02", "r05"):
        record = run / "publication-files" / f"{release}.json"
        if not record.is_file():
            continue
        accepted = s.read(record)
        try:
            original = file_under(work, accepted["path"], "out")
        except (FileNotFoundError, ValueError):
            continue
        if s.digest(original.read_bytes()) == accepted["sha256"]:
            original.unlink()


def verify_handoff(work, image):
    names = ("input/ticket.txt", "input/live.json")
    expected = [s.digest((work/name).read_bytes()) for name in names]
    for _ in range(5):
        result = shell(work,"sha256sum " + " ".join(names),"docker",writable=s.WRITABLE,
                       image=image,mount="/workspace",check_runtime=True,timeout=10)
        seen = [line.split()[0] for line in result["output"].splitlines() if line.split()]
        if result["status"] == 0 and seen == expected:
            return
        time.sleep(0.4)
    raise RuntimeError("Docker could not read the frozen shift handoff")


def run(dest, *, model=MODEL):
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    (dest / "trace").mkdir()
    image = subprocess.check_output(["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True).strip()
    cli = subprocess.check_output(["claude","--version"],text=True).strip()
    url, key = provider(model)
    s.setup(dest / "work")
    sid = str(uuid.uuid4())
    manifest = dict(
        protocol=s.VERSION, scoring=s.SCORING, session=sid, model=model, cli=cli,
        harness="Claude Code", status="running", image=image, turns=[],
        git=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=s.HERE, text=True).strip(),
        started_at=datetime.now(timezone.utc).isoformat(), instance=s.INSTANCE,
    )
    s.write(dest/"manifest.json",manifest)
    try:
        with tempfile.TemporaryDirectory(prefix="wind-client-") as path, Gateway(
            key,dest,model=model,url=url,allowed=ALLOWED,timeout=600,
            direct_response=model == LOCAL_QWEN,
            private_markers=("tasks/c3/wind/grade.py","tasks/c3/wind/reference.py","liander.json.gz", "WIND_ORACLE_PRIVATE"),
        ) as gateway:
            client = Path(path)
            (client / "desk").mkdir()
            for t in range(1,11):
                prompt = s.release(dest,t)
                if t == 10:
                    remove_lost_outputs(dest)
                verify_handoff(dest/"work",image)
                (dest/"trace"/f"prompt-{t}.txt").write_text(prompt,encoding="utf-8")
                config = {"mcpServers":{"wind":{
                    "command":sys.executable,
                    "args":["-m","tasks.c3.wind.run","--serve",str(dest),str(t),image],
                    "env":{"PYTHONPATH":str(s.HERE.parents[2]), "DOCKER_HOST":os.environ.get("DOCKER_HOST","unix:///var/run/docker.sock")},
                }}}
                n = run_claude(dest,t,gateway,sid,prompt,client,config=config,context=CONTEXT,
                               allowed=ALLOWED,first_session=t==1)
                take_snapshot(dest,t)
                manifest["turns"].append(dict(turn=t,calls=n))
                s.write(dest/"manifest.json",manifest)
                print(t,n,flush=True)
        manifest["status"]="complete"
    except BaseException:
        manifest["status"]="error"
        raise
    finally:
        manifest["ended_at"]=datetime.now(timezone.utc).isoformat()
        s.write(dest/"manifest.json",manifest)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--serve"]:
        serve(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("dest",type=Path)
        run(parser.parse_args().dest.resolve())
