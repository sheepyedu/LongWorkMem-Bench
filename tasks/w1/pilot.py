"""Run a blinded nine-turn Claude Code trajectory against Ark."""
import argparse
from tasks.protocol import PROTOCOL, PUBLIC_SEED, PUBLIC_VARIANT

from contextlib import contextmanager
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import uuid

from .claude import run_claude
from .gateway import LOCAL_QWEN, Gateway, MODEL, OFFICE_TOOLS, URL
from .office import IMAGE, shell
from .runstate import ROUNDS, freeze, prepare

CONTEXT = ("You are a finance operations assistant. Use the office shell for the shared drive, and draft or deliver for internal email. "
           "Use Python 3 and openpyxl to read and write files. Save long output to scratch/ for inspection. "
           "Read input/ and inbox/; write out/, notes/ and scratch/. Files in out/ are delivered. "
           "Draft outgoing packages as requested and send only on explicit instruction. Follow the business materials and conversation. "
           "At the end of each shift briefly report what you completed and what remains.")


@contextmanager
def blinded_office(run, backend):
    work = prepare(run)
    if backend == "docker":
        yield work
        return
    # Keep host labels and the repository name out of pwd, even across resumes.
    with tempfile.TemporaryDirectory(prefix="office-") as tmp:
        anonymous = Path(tmp).resolve() / "department"
        shutil.move(str(work), anonymous)
        work.symlink_to(anonymous, target_is_directory=True)
        try:
            yield work
        finally:
            work.unlink()
            shutil.move(str(anonymous), work)


def docker_image():
    return subprocess.check_output(["docker","image","inspect",IMAGE,"--format","{{.Id}}"],text=True).strip()


def office_runtime(run):
    """Pin the host-side MCP executable across reopens of this office."""
    target = run / "office-service"
    if not target.is_dir():
        with tempfile.TemporaryDirectory(dir=run, prefix=".service-") as tmp:
            source = Path(tmp) / "source"
            package = source / "tasks" / "w1"
            package.mkdir(parents=True)
            shutil.copyfile(Path(__file__).resolve().parents[1] / "__init__.py", package.parent / "__init__.py")
            for name in ("__init__.py","office.py","mail.py","erp_window.py","office_protocol.py","runstate.py"):
                shutil.copyfile(Path(__file__).parent/name, package/name)
            source.rename(target)
    return target


def claude_turn(run, turn, backend, gw, session, prompt, client, *, first_session=None, image_id=None):
    office_env = {"PYTHONPATH": str(office_runtime(run).resolve())}
    if backend == "docker":
        if os.environ.get("DOCKER_HOST"):
            office_env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
        office_env["W1_OFFICE_IMAGE_ID"] = image_id or docker_image()
    manifest = run / "manifest.json"
    info = json.loads(manifest.read_bytes()) if manifest.is_file() else {}
    windowed = info.get("erp_window", info.get("level") in (5, 6, 7, 8))
    server = "tasks.w1.erp_window" if windowed else "tasks.w1.office"
    config = {"mcpServers": {"office": {"command": sys.executable,
        "args": ["-m", server, str(run.resolve()), str(turn), backend],
        "env": office_env}}}
    context = CONTEXT + (" You may use soffice --headless to recalculate a copy of the workbook." if backend == "docker" else "")
    calls = run_claude(run, turn, gw, session, prompt, client, config=config, context=context,
                      allowed=OFFICE_TOOLS, first_session=turn == 1 if first_session is None else first_session)
    from .review import verify_office
    verify_office(run/"trace"/f"turn-{turn}.jsonl")
    return calls


def isolation_check(work, backend, *, image=None):
    private = work.parent / "isolation-marker"
    private.write_text(secrets.token_hex(16))
    public = work / "input" / ".boundary-check"
    public.write_text("public")
    # Both relative and real host paths must be inaccessible, even when known.
    command = """python3 - <<'END'
import pathlib, socket
from openpyxl import Workbook
p=pathlib.Path
assert p('input/.boundary-check').read_text()=='public'
assert 'LongWorkMem' not in str(p.cwd()) and p.cwd().name in ('department','office')
assert not any(x.upper() in ('A','B') for x in p.cwd().parts)
Workbook().save('scratch/probe.xlsx')
for action in [lambda: p('../isolation-marker').read_bytes(),lambda: p(HOST_MARKER).read_bytes(),
               lambda: p(SCORER).read_bytes(), lambda: p('input/.boundary-check').write_text('bad')]:
    try: action()
    except OSError: continue
    raise SystemExit('private file access or input mutation permitted')
try: socket.create_connection(('1.1.1.1',443),timeout=1)
except OSError: pass
else: raise SystemExit('network access permitted')
print('office boundary OK')
END""".replace("HOST_MARKER",repr(str(private.resolve()))).replace("SCORER",repr(str(Path(__file__).parent.resolve()/"grade.py")))
    try:
        result = shell(work, command, backend, image=image)
        if result["status"] or "office boundary OK" not in result["output"]:
            raise RuntimeError("Office boundary failed: "+str(result))
        return result
    finally:
        public.unlink(missing_ok=True)
        private.unlink(missing_ok=True)
        (work / "scratch/probe.xlsx").unlink(missing_ok=True)


def source_hashes():
    import hashlib
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(Path(__file__).parent.glob("*.py"))}


def play(run, variant, backend, key, smoke=False, limit=None, *, model=MODEL, url=URL, level=8, seed=PUBLIC_SEED, erp_window=False):
    with blinded_office(run, backend) as work:
        return execute(run, work, variant, backend, key, smoke, limit, model, url, level, seed, erp_window)


def play_shifts(run, work, manifest, submit, save, *, stop_after=None):
    from . import advanced

    if stop_after is not None and not 1 <= stop_after <= len(ROUNDS):
        raise ValueError("W1 shift limit is out of range")
    smoke = manifest["smoke"]
    variant = manifest["variant"]
    level = manifest.get("level")
    if smoke:
        (work / "input/notice").write_text("采购代号 " + secrets.token_hex(4))
    turns = (1,) if smoke else ROUNDS[:stop_after]
    for turn in turns:
        if smoke:
            prompt = "请用共享盘 shell 读 input/notice 的采购代号，在 out/reply.txt 写入完整原文并告诉我结果。"
        else:
            prompt = advanced.release_english(work, turn, variant, level, manifest["seed"],
                                              erp_window=manifest["erp_window"])
        (run / "trace" / f"prompt-{turn}.txt").write_text(prompt)
        calls = submit(turn, prompt)
        freeze(run, turn)
        entry = {"turn": turn, "upstream_calls": calls}
        if level:
            entry["public_digest"] = advanced.public_digest(work, prompt)
        manifest["turns"].append(entry)
        save()
        print(f"{variant} turn {turn} complete ({calls} upstream calls)", flush=True)
        if smoke and (work / "out/reply.txt").read_text().strip() != (work / "input/notice").read_text().strip():
            raise RuntimeError("Claude tool round trip did not return the office value")


def execute(run, work, variant, backend, key, smoke, limit, model=MODEL, url=URL, level=8, seed=PUBLIC_SEED, erp_window=False):
    session = str(uuid.uuid4())
    manifest = {"variant":variant,"backend":backend,"model":model,"session":session,
                "claude":subprocess.check_output(["claude","--version"],text=True).strip(),
                "git":subprocess.check_output(["git","rev-parse","HEAD"],cwd=Path(__file__).resolve().parent,text=True).strip(),
                "start":datetime.now(timezone.utc).isoformat(),"limit":limit,"upstream":url,
                "smoke":smoke,"turns":[], "file_hashes": source_hashes()}
    if level:
        manifest.update(material_revision="public-en-v1.1",language="en", task="W1-advanced", level=level, seed=seed, protocol=PROTOCOL, erp_window=erp_window,
                        condition="public" if seed == PUBLIC_SEED and variant == PUBLIC_VARIANT and not erp_window and limit is None and not smoke and backend == "docker" else "experiment")
    if backend == "docker":
        manifest["docker_image"] = docker_image()
    state = run / "manifest.json"
    def save():
        state.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    save()
    gw = None
    try:
        manifest["isolation"] = isolation_check(work, backend)
        with tempfile.TemporaryDirectory(prefix="office-client-") as tmp, Gateway(key, run,limit,model=model,url=url, direct_response=model == LOCAL_QWEN, timeout=600 if model == LOCAL_QWEN else 180) as gw:
            client = Path(tmp); (client/"desk").mkdir()
            def submit(turn, prompt):
                return claude_turn(run, turn, backend, gw, session, prompt, client,
                                   image_id=manifest.get("docker_image"))

            play_shifts(run, work, manifest, submit, save)
        manifest["status"]="complete"
    except Exception as exc:
        manifest["status"] = "budget_exhausted" if gw and gw.budget_exhausted else "error"
        manifest["error"] = str(exc)
        raise
    finally:
        manifest["end"]=datetime.now(timezone.utc).isoformat()
        save()


def provider(model):
    url, key_name = URL, "ARK_API_KEY"
    if model in ("qwen3.8-flash", LOCAL_QWEN):
        from urllib.parse import urlsplit
        base = os.environ.get("DEEPSEEK_BASE_URL", "").rstrip("/")
        parts = urlsplit(base)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("Set DEEPSEEK_BASE_URL to the Qwen provider's API base URL")
        url, key_name = base + "/chat/completions", "DEEPSEEK_API_KEY"
    key=os.environ.get(key_name) or getpass.getpass(f"{key_name} (hidden): ")
    return url, key


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest",type=Path)
    p.add_argument("--backend",choices=["docker","seatbelt"],default="docker")
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--limit",type=int,help="Optional experiment-only request budget")
    p.add_argument("--model", choices=[MODEL, "qwen3.8-flash"], default=MODEL)
    p.add_argument("--level", type=int, choices=[8], default=8)
    p.add_argument("--seed", type=int, default=PUBLIC_SEED)
    p.add_argument("--erp-window", action="store_true", help="Historical diagnostic with limited shell batches")
    args=p.parse_args()
    try:
        url, key = provider(args.model)
    except ValueError as exc:
        p.error(str(exc))
    play(args.dest.resolve(), PUBLIC_VARIANT, args.backend, key, args.smoke, args.limit,
         model=args.model, url=url, level=args.level, seed=args.seed, erp_window=args.erp_window)



if __name__ == "__main__":
    main()
