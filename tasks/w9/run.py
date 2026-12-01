"""Offline acceptance and one continuous, isolated native Codex session."""

import argparse
import json
import subprocess
from pathlib import Path
from .flow import advance, digest, init, save, seal
from .grade import grade
from .office import IMAGE, operate
from .codex_helpers import specs
from tasks.codex_client import Client
from tasks.codex_trace import native_usage


def fingerprint():
    import hashlib

    root = Path(__file__).parent
    live = [
        p
        for p in root.rglob("*")
        if p.is_file()
        and (
            p.suffix in (".py", ".md", ".sh")
            or p.name in ("requirements.txt", "Dockerfile")
        )
        and "__pycache__" not in p.parts
        and p.name != "README.md"
    ]
    live.extend(
        Path(__file__).parents[1] / p
        for p in ("codex_client.py", "codex_trace.py", "w1/office.py")
    )
    return hashlib.sha256(
        "".join(
            str(p.relative_to(root.parents[1])) + digest(p) for p in sorted(live)
        ).encode()
    ).hexdigest()


def image_id():
    return subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True
    ).strip()


def verify_mount(run, t):
    # Compare the complete released inventory, read bytes in Docker, check writes and isolation.
    available = {}
    for n in range(1, t + 1):
        available.update(json.loads((run / "releases" / f"{n:02}.json").read_text()))
    cmd = """python3 - <<'CHECK'
from pathlib import Path
import hashlib,json,os
from shutil import which
from tempfile import NamedTemporaryFile
import pandas, openpyxl
p=Path('/work')
files={str(x.relative_to(p)):hashlib.sha256(x.read_bytes()).hexdigest() for folder in ('input','inbox') for x in (p/folder).rglob('*') if x.is_file()}
assert not Path('/work/world_truth.json').exists() and not Path('/work/desk.sqlite').exists()
assert set(x.name for x in p.iterdir())=={'out','scratch','notes','input','inbox'}
assert not os.access('/work/input',os.W_OK) and not os.access('/work/inbox',os.W_OK)
assert {p.name for p in Path('/sys/class/net').iterdir()}=={'lo'}
status=dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
assert int(status['CapEff'],16)==0 and int(status['NoNewPrivs'])==1
assert os.statvfs('/').f_flag & os.ST_RDONLY and os.statvfs('/work').f_flag & os.ST_RDONLY
assert not any(Path(p).exists() for p in ('/var/run/docker.sock','/run/containerd/containerd.sock'))
assert not {'ARK_API_KEY','OPENAI_API_KEY','ANTHROPIC_API_KEY','DEEPSEEK_API_KEY'}.intersection(os.environ)
assert which('soffice') and pandas.__version__ and openpyxl.__version__
for n in ('out','scratch','notes'):
    with NamedTemporaryFile(dir=p/n) as q: q.write(b'ok');q.flush()
print(hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest())
CHECK"""
    import hashlib

    expected = hashlib.sha256(
        json.dumps(available, sort_keys=True).encode()
    ).hexdigest()
    result = operate(run, t, "shell", {"command": cmd})
    if result["status"] or result["output"].strip() != expected:
        raise RuntimeError(f"Docker mount did not match release {t}: {result}")


def live(run, receipt, effort="low", note_cap=None):
    gate = json.loads(receipt.read_text())
    if (
        gate.get("passed") is not True
        or gate.get("fingerprint") != fingerprint()
        or gate.get("image") != image_id()
    ):
        raise RuntimeError(
            "Complete the frozen offline acceptance for this exact package and image first."
        )
    init(run)
    meta = json.loads((run / "manifest.json").read_text())
    meta.update(
        model="gpt-6.1-terra",
        effort=effort,
        harness="codex-app-server",
        image=image_id(),
        status="running",
        acceptance=digest(receipt),
        source=fingerprint(),
        note_cap=note_cap,
        turns=[],
    )
    if note_cap is not None and note_cap <= 0:
        raise ValueError("Positive note budget required.")
    save(run / "manifest.json", meta)
    try:
        with Client(
            run,
            meta["model"],
            effort,
            single_agent=True,
            allow_empty_resource_listing=True,
        ) as client:
            thread = client.start(
                "You are Northstar Holdings' group operating controller. Manage the continuous engagement using the delegated office tools. Materials and decisions persist across desks. Read the opening Operating delegation and Branch code directory.",
                specs(),
                language="en",
            )
            meta["thread"] = thread
            for t in range(1, 10):
                prompt = advance(run, t)
                verify_mount(run, t)
                if note_cap:
                    prompt += f" Research condition: keep durable notes within {note_cap} Unicode characters. Scratch is cleared between desks."
                (run / "trace" / f"prompt-{t}.txt").write_text(prompt)

                def call(name, args):
                    return operate(run, t, name.removeprefix("office_"), args)

                answer, usage = client.turn(t, prompt, call)
                (run / "trace" / f"answer-{t}.txt").write_text(answer)
                if note_cap:
                    import shutil

                    stored = sum(
                        len(p.read_text(errors="replace"))
                        for p in (run / "work/notes").rglob("*")
                        if p.is_file() and not p.is_symlink()
                    )
                    if stored > note_cap:
                        raise RuntimeError("Research-condition note budget exceeded.")
                    shutil.rmtree(run / "work/scratch")
                    (run / "work/scratch").mkdir()
                seal(run, t)
                meta["turns"].append(
                    dict(turn=t, session=thread, attempts=[t], usage=usage)
                )
                save(run / "manifest.json", meta)
                print(f"Sealed desk {t}/9.", flush=True)
        meta["status"] = "complete"
        save(run / "manifest.json", meta)
        save(run / "usage.json", native_usage(run, meta))
        save(run / "grade.json", grade(run))
        from .audit import audit

        audit(run)
    except BaseException:
        meta["status"] = "interrupted"
        save(run / "manifest.json", meta)
        raise


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    for name in ("accept", "live", "grade", "audit"):
        p = sub.add_parser(name)
        p.add_argument("run", type=Path)
        if name == "live":
            p.add_argument("--receipt", type=Path, required=True)
            p.add_argument("--effort", choices=("low", "medium", "high"), default="low")
            p.add_argument("--note-cap", type=int)
    opt = parser.parse_args()
    run = opt.run.resolve()
    if opt.mode == "live":
        live(run, opt.receipt, opt.effort, opt.note_cap)
    if opt.mode == "accept":
        from .release import accept

        accept(run)
    if opt.mode == "grade":
        result = grade(run)
        print(
            json.dumps(
                {k: result[k] for k in ("total", "groups", "format_findings")}, indent=2
            )
        )
    if opt.mode == "audit":
        from .audit import audit

        print(audit(run)["usage"])


if __name__ == "__main__":
    main()
