"""Run the public continuous release desk through Claude Code and DeepSeek Flash."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

from tasks.w1.claude import run_claude
from tasks.w1.gateway import LOCAL_QWEN, Gateway, MODEL, URL
from tasks.w1.runstate import prepare, freeze
from .grade import SCORING_REVISION, grade
from .scenario import ROUNDS
from .visibility import await_inbox
from .quota import world
from .office import ALLOWED, invoke


def save(path, value):
    stage = path.with_suffix(".tmp")
    stage.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    stage.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def boundary(run, image):
    command = """python3 - <<'PYCODE'
import os,socket
from pathlib import Path
from openpyxl import load_workbook
assert Path.cwd()==Path('/office') and Path('input/办公室/发布规程.txt').is_file()
assert not Path('../trace').exists() and not Path('mail').exists()
assert not any(x in os.environ for x in ('ARK_API_KEY','ANTHROPIC_API_KEY'))
for action in [lambda: Path('input/.probe').write_text('bad'),lambda:socket.create_connection(('1.1.1.1',443),1)]:
 try: action()
 except OSError: pass
 else: raise RuntimeError('unexpected access')
assert '交割' in load_workbook('out/交接.xlsx',read_only=True).sheetnames
p=Path('scratch/.probe');p.write_text('ready');assert p.read_text()=='ready';p.unlink()
print('workspace ready')
PYCODE"""
    if (run / "source-materials").is_dir():
        from tasks.office_language.catalog import catalog
        command = catalog("w4").symbol(command)
    result = invoke(run,1,image,"shell",{"command":command})
    if result["status"] or "workspace ready" not in result["output"]:
        raise RuntimeError("Docker isolation or mount failure: " + str(result))
    return result


QUOTA_CONTEXT = "你是四站服务运营专员。用 office 工具读 input/办公室/发布规程.txt，按业务日处理 inbox。共享盘可用 Python/openpyxl/Calc，out/notes/scratch 跨轮保留。简报只写本轮结果与未结事项。"


EN_CONTEXT = ("You operate four service stations. Read input/Office/ReleaseProcedures.txt using the office tools and handle each day's inbox. "
              "Python, openpyxl and Calc are available. out/, notes/ and scratch/ persist. Briefly report this shift's results and outstanding work.")

def initialize_english(work):
    from tasks.office_language.materials import publish
    publish(work, "w4", world.initialize)

def english_shift(work, day):
    from tasks.office_language.materials import publish
    from .english import prompt
    publish(work,"w4",lambda original:world.release(original,day))
    return prompt(day)

def run(dest, edition="4.6", *, model=MODEL):
    if edition != "4.6":
        raise ValueError("W4 final requires edition 4.6")
    if model == MODEL:
        key, url = os.environ["ARK_API_KEY"], URL
    elif model in ("qwen3.8-flash", LOCAL_QWEN):
        key = os.environ["QWEN_API_KEY"]
        url = os.environ["QWEN_BASE_URL"].rstrip("/") + "/chat/completions"
    else:
        raise ValueError("Unsupported W4 Claude model")
    image = subprocess.check_output(
        ["docker", "image", "inspect", "longworkmem-release:1", "-f", "{{.Id}}"],
        text=True,
    ).strip()
    work = prepare(dest)
    initialize_english(work)
    sid = str(uuid.uuid4())
    meta = dict(
        protocol="w4-release-v4",
        release_revision=edition,
        language="en",
        material_revision="public-en-v1",
        mail_help_revision=2,
        scoring_revision=SCORING_REVISION,
        seed=17217,
        variant="A",
        model=model,
        session=sid,
        harness="Claude Code",
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        image=image,
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True
        ).strip(),
        reasoning="disabled" if model == LOCAL_QWEN else "provider-default",
        limit=None,
        start=now(),
        status="running",
        turns=[],
    )
    save(dest / "manifest.json", meta)
    try:
        meta["isolation"] = boundary(dest, image)
        with (
            tempfile.TemporaryDirectory(prefix="desk-client-") as tmp,
            Gateway(
                key,
                dest,
                model=model,
                url=url,
                allowed=ALLOWED,
                timeout=600,
                direct_response=model == LOCAL_QWEN,
                private_markers=(
                    "tasks/w4/grade",
                    "W4_NIGHT_GRADER_3a9",
                    "W4_PRIVATE_ORACLE_7cf2",
                    "W4_QUOTA_PRIVATE_A79",
                    "w4-implementation",
                ),
            ) as gw,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()
            for t in ROUNDS:
                prompt = english_shift(work,t)
                meta.setdefault("inbox_visibility", []).append(
                    await_inbox(dest, t, image, mixed=True)
                )
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)
                cfg = {
                    "mcpServers": {
                        "office": {
                            "command": sys.executable,
                            "args": ["-m", "tasks.w4.office", str(dest), str(t), image],
                            "env": {
                                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                                "DOCKER_HOST": os.environ.get(
                                    "DOCKER_HOST", "unix:///var/run/docker.sock"
                                ),
                            },
                        }
                    }
                }
                calls = run_claude(
                    dest,
                    t,
                    gw,
                    sid,
                    prompt,
                    client,
                    config=cfg,
                    context=EN_CONTEXT,
                    allowed=ALLOWED,
                    first_session=t == 1,
                )
                freeze(dest, t, rounds=ROUNDS)
                meta["turns"].append({"turn": t, "calls": calls, "end": now()})
                save(dest / "manifest.json", meta)
                print(f"R{t}/12 {calls} requests", flush=True)
        meta["status"] = "complete"
    except BaseException:
        meta["status"] = "error"
        raise
    finally:
        meta["end"] = now()
        save(dest / "manifest.json", meta)
    save(dest / "grade.json", grade(dest))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument("--edition", choices=("4.6",), default="4.6")
    p.add_argument("--model", choices=(MODEL, "qwen3.8-flash"), default=MODEL)
    p.add_argument("--replay", action="store_true")
    a = p.parse_args()
    dest = a.dest.resolve()
    if a.replay:
        print(json.dumps(grade(dest), ensure_ascii=False, indent=2))
    else:
        run(dest, a.edition, model=a.model)
