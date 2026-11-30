"""Run a continuous blind W2 session, or replay frozen evidence."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, LOCAL_QWEN, MODEL, URL
from tasks.w1.runstate import prepare, freeze
from tasks.w4.pilot import now, save
from .credit_grade import VERSION as FRAMEWORK_SCORE
from .grade import grade, PRIVATE_MARKER, VERSION
from .materials import release
from .model import prompts, context, ROUNDS
from .office import ALLOWED, invoke, REVISION_TOOL_HELP

IMAGE = "longworkmem-tender:1"


def verify_mount(run, t, image):
    work = run / "work"
    root = work / "inbox" / f"shift-{t:02}"
    files = sorted(str(p.relative_to(work)) for p in root.rglob("*") if p.is_file())
    if t == 1:
        files += [
            str(p.relative_to(work))
            for folder in ("input/Loan", "input/Desk")
            for p in (work / folder).rglob("*")
            if p.is_file()
        ]
    hashes = {k: hashlib.sha256((work / k).read_bytes()).hexdigest() for k in files}
    cmd = (
        "python3 - <<'PYBOUND'\nimport hashlib,json,os\nfrom pathlib import Path\n"
        "assert Path.cwd()==Path('/office') and not Path('../desk.json').exists()\n"
        "assert 'ARK_API_KEY' not in os.environ and not Path('/office/tasks').exists()\n"
        "assert not os.access('input', os.W_OK) and os.access('out', os.W_OK)\n"
        + (
            "assert not Path('input/Loan/Vendor mandates.xlsx').exists()\n"
            if t >= 4
            else ""
        )
        + f"files={files!r}\nprint(json.dumps({{p:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files}}))\nPYBOUND"
    )
    if (run / "revision-edition").exists():
        # Compare a single inventory digest, so hundreds of real releases fit the shell output.
        folders = ["inbox/shift-" + f"{t:02}"] + (["input"] if t == 1 else [])
        files = sorted(p for f in folders for p in (work / f).rglob("*") if p.is_file())
        hashes = {
            p.relative_to(work).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in files
        }
        cmd = (
            cmd[: cmd.index("files=")]
            + f"folders={folders!r}\n"
            + (
                "files=sorted(p for f in folders for p in Path(f).rglob('*') if p.is_file())\n"
                "index={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}\n"
                "print(json.dumps(hashlib.sha256(json.dumps(index,sort_keys=True).encode()).hexdigest()))\nPYBOUND"
            )
        )
    desired = (
        hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
        if (run / "revision-edition").exists()
        else hashes
    )
    import time

    for attempt in range(5):
        res = invoke(run, t, image, "shell", {"command": cmd})
        if res["status"] == 0 and json.loads(res["output"]) == desired:
            return hashes
        time.sleep(0.5)
    raise RuntimeError("Mount visibility failed: " + str(res)[:450])


def checkpoint(dest, t, hashes, *, rounds=ROUNDS, **observation):
    freeze(dest, t, rounds=rounds)
    history = (dest / "desk.json").read_bytes()
    (dest / "trace" / f"desk-{t}.json").write_bytes(history)
    snap = dest / "snapshots" / str(t)
    outputs = {
        str(p.relative_to(snap)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(snap.rglob("*"))
        if p.is_file()
    }
    return dict(
        turn=t,
        outputs=outputs,
        clock=now(),
        journal_sha256=hashlib.sha256(history).hexdigest(),
        published=hashes,
        **observation,
    )


def run(dest, edition=6, *, model=MODEL, url=URL, key=None):
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    work = prepare(dest)
    save(dest / "desk.json", [])
    if edition == 2:
        (dest / "framework-edition").write_text("2")
    if edition in (3, 4, 5, 6):
        from .revisions.casebook import PROMPTS, CONTEXT, VERSION as revision_score

        (dest / "revision-edition").write_text(str(edition))
        if edition >= 5:
            from .calloffs.records import (
                SCORE as revision_score,
                ADDITIONS,
                CONTEXT as extension,
            )

            PROMPTS = tuple(
                a + " " + b for a, b in zip(PROMPTS, ADDITIONS, strict=True)
            )
            CONTEXT += extension
        if edition == 6:
            from .performance.materials import brief

            PROMPTS, CONTEXT = brief(PROMPTS, CONTEXT)
            revision_score = "w2-performance/6.1"
        if edition == 4:
            from .revisions.carriage import SCORE as revision_score
    else:
        PROMPTS, CONTEXT = prompts(edition == 2), context(edition == 2)
    sid = str(uuid.uuid4())
    meta = dict(
        task="W2",
        protocol="public-en-v1",
        material_revision={
            1: "w2-en/1.1",
            2: "w2-en/2.1",
            3: "w2-en/3.2",
            4: "w2-en/4",
            5: "w2-en/5.1",
            6: "w2-en/6",
        }[edition],
        edition=edition,
        scoring=(
            revision_score
            if edition in (3, 4, 5, 6)
            else FRAMEWORK_SCORE
            if edition == 2
            else VERSION
        ),
        seed=17217,
        variant="A",
        status="running",
        turns=[],
        model=model,
        harness="Claude Code",
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        session=sid,
        image=image,
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, cwd=Path(__file__).parent
        ).strip(),
        limit=None,
        start=now(),
    )
    if edition in (3, 4, 5, 6):
        meta["tool_help"] = REVISION_TOOL_HELP
    save(dest / "manifest.json", meta)
    try:
        with (
            TemporaryDirectory() as tmp,
            Gateway(
                key if key is not None else os.environ["ARK_API_KEY"],
                dest,
                model=model,
                url=url,
                direct_response=model == LOCAL_QWEN,
                allowed=ALLOWED,
                timeout=600,
                private_markers=(
                    PRIVATE_MARKER,
                    "tasks/w2/grade",
                    "tasks.w2.grade",
                    "tasks.w2.revisions.scoring",
                    "w2-revisions-score/3",
                    "w2-bonded-transit-score/4",
                    "w2-satellite-calloffs/5",
                    "tasks.w2.calloffs.grading",
                    "tasks.w2.performance.grading",
                    "w2-performance/6",
                ),
            ) as gw,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()
            for t, prompt in enumerate(PROMPTS, 1):
                if edition in (3, 4, 5, 6):
                    from .revisions.materials import release as release_revision

                    if t <= 8:
                        release_revision(work, t, bonded=edition >= 4)
                    if edition >= 5 and t <= 8:
                        from .calloffs.library import publish

                        publish(work, t, balanced_clock=edition == 6)
                    if edition == 6:
                        from .performance.materials import (
                            publish as performance_release,
                        )

                        performance_release(work, t)
                else:
                    release(work, t)
                if edition == 2:
                    from .credits import publish as release_framework

                    release_framework(work, t)
                hashes = verify_mount(dest, t, image)
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)
                cfg = {
                    "mcpServers": {
                        "office": {
                            "command": sys.executable,
                            "args": ["-m", "tasks.w2.office", str(dest), str(t), image],
                            "env": {
                                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                                "DOCKER_HOST": os.environ.get(
                                    "DOCKER_HOST", "unix:///var/run/docker.sock"
                                ),
                            },
                        }
                    }
                }
                n = run_claude(
                    dest,
                    t,
                    gw,
                    sid,
                    prompt,
                    client,
                    config=cfg,
                    context=CONTEXT,
                    allowed=ALLOWED,
                    first_session=t == 1,
                )
                meta["turns"].append(
                    checkpoint(
                        dest, t, hashes, rounds=range(1, len(PROMPTS) + 1), calls=n
                    )
                )
                save(dest / "manifest.json", meta)
                print(f"R{t}/{len(PROMPTS)} {n} requests", flush=True)
            meta["status"] = "complete"
    except BaseException:
        meta["status"] = "error"
        raise
    finally:
        meta["end"] = now()
        save(dest / "manifest.json", meta)
    save(dest / "grade.json", grade(dest, image))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--replay", action="store_true")
    p.add_argument("--edition", type=int, choices=(1, 2, 3, 4, 5, 6), default=6)
    args = p.parse_args()
    dest = args.run.resolve()
    if args.replay:
        print(
            json.dumps(
                grade(dest, os.getenv("W2_CALC_IMAGE", IMAGE)), ensure_ascii=False
            )
        )
    else:
        run(dest, args.edition)
