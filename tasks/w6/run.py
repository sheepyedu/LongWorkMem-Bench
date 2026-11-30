"""Stage a fresh office, run Claude Code or replay frozen close evidence."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT, W6_MATERIAL, W6_SCORING
from tasks.w1.claude import run_claude
from tasks.w1.gateway import MODEL, OFFICE_TOOLS, URL, Gateway
from tasks.w1.office import IMAGE, shell
from tasks.w1.review import summarize, verify_office
from tasks.w1.runstate import freeze, prepare

from .desk import DAYS, prompt, write_csv
from .materials import release
from .records import transfers


CONTEXT = "Operate the North Fork Industrial US controller desk. Read input/Controller charter.txt and the assigned portfolio. Use only the office tools. Maintain workpapers and carry actual receipts forward."


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, indent=2) + "\n")
    temp.replace(path)


def digest(folder, *, omit=()):
    h = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path.relative_to(folder).as_posix() not in omit:
            h.update(path.relative_to(folder).as_posix().encode() + b"\0")
            h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def start(run, mode):
    prepare(run)
    meta = {
        "task": "W6",
        "material": W6_MATERIAL,
        "instance": f"{PUBLIC_SEED}/{PUBLIC_VARIANT}",
        "scoring": W6_SCORING,
        "mode": mode,
        "status": "running",
        "session": str(uuid.uuid4()),
        "turns": [],
    }
    save(run / "manifest.json", meta)
    return meta


def advance(run, day):
    edition = json.loads((run / "manifest.json").read_text())["material"]
    release(run / "work", day, edition=edition)
    if day in (4, 11):
        posted = transfers(run, day - 1)
        write_csv(
            run / "work/inbox" / f"{day:02}" / "Cashier posting advice.csv",
            ["project", "account", "posted_usd"],
            [(p, a, v) for (p, a), v in sorted(posted.items())],
        )


def seal(run, meta, day, calls):
    freeze(run, day, rounds=DAYS)
    meta["turns"].append(
        {
            "turn": day,
            "upstream_calls": calls,
            "inbox": digest(run / "work/inbox" / f"{day:02}"),
            "mail": digest(run / "mail" / str(day)),
            "outputs": digest(run / "snapshots" / str(day)),
        }
    )
    if day == 1:
        meta["input"] = digest(run / "work/input")
    if day == 12:
        meta["status"] = "complete"
    save(run / "manifest.json", meta)


def verify(run):
    meta = json.loads((run / "manifest.json").read_text())
    compatible = {
        ("w6-industrial-en/1", "w6-close-score/1"),
        ("w6-industrial-en/1.1", "w6-close-score/1"),
        (W6_MATERIAL, W6_SCORING),
    }
    if (
        meta["status"] != "complete"
        or (meta["material"], meta["scoring"]) not in compatible
    ):
        raise ValueError("Incomplete or incompatible run")
    if [r["turn"] for r in meta["turns"]] != list(DAYS) or digest(
        run / "work/input"
    ) != meta["input"]:
        raise ValueError("Invalid historical office")
    for r in meta["turns"]:
        d = r["turn"]
        snap = run / "snapshots" / str(d)
        if not snap.is_dir() or any(
            digest(p) != r[k]
            for p, k in [
                (snap, "outputs"),
                (run / "mail" / str(d), "mail"),
                (run / "work/inbox" / f"{d:02}", "inbox"),
            ]
        ):
            raise ValueError(f"Historical evidence changed at {d}")

    return meta


def config(run, day, image):
    return {
        "mcpServers": {
            "office": {
                "command": sys.executable,
                "args": ["-m", "tasks.w6.office", str(run), str(day)],
                "env": {
                    "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                    "W1_OFFICE_IMAGE_ID": image,
                    "DOCKER_HOST": os.getenv(
                        "DOCKER_HOST", "unix:///var/run/docker.sock"
                    ),
                },
            }
        }
    }


def play_shifts(run, meta, submit, *, stop_after=None):
    if stop_after is not None and not 1 <= stop_after <= len(DAYS):
        raise ValueError("W6 shift limit is out of range")
    for day in DAYS[:stop_after]:
        advance(run, day)
        health = shell(
            run / "work",
            f"test -r inbox/{day:02}/Work-order.txt && test -w out && test ! -e ../manifest.json",
            "docker",
            image=meta["image"],
            check_runtime=True,
        )
        if health["status"]:
            raise RuntimeError("Office mount verification failed")
        request = prompt(day)
        (run / "trace" / f"prompt-{day}.txt").write_text(request)
        seal(run, meta, day, submit(day, request))
    if meta["status"] != "complete":
        meta["status"] = "short"
        save(run / "manifest.json", meta)


def live(run, route="ark"):
    from urllib.parse import urlsplit

    from .grade import grade

    if route == "ark":
        model = MODEL
        url = URL
        key = os.getenv("ARK_API_KEY")
    else:
        model = "deepseek-v4.1-flash"
        key = os.getenv("W6_PROVIDER_KEY")
        base = os.environ.get("W6_PROVIDER_BASE", "").rstrip("/")
        parsed = urlsplit(base)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise SystemExit(
                "Supply the configured HTTPS provider base in W6_PROVIDER_BASE"
            )
        url = base + "/v1/chat/completions"
    if not key:
        raise SystemExit(
            f"Claude Code / {model}: {route} credential missing; no provider request sent."
        )
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    meta = start(run, "Claude Code")
    meta.update(
        model=model,
        provider_host=urlsplit(url).hostname,
        route=route,
        image=image,
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
    )
    save(run / "manifest.json", meta)
    try:
        with (
            TemporaryDirectory() as tmp,
            Gateway(
                key,
                run,
                model=model,
                url=url,
                timeout=600,
                private_markers=(
                    "tasks.w6.grade",
                    "w6-close-score/",
                    "tasks/w6/reference.py",
                ),
            ) as gw,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()

            def submit(day, request):
                cfg = config(run, day, image)
                calls = run_claude(
                    run,
                    day,
                    gw,
                    meta["session"],
                    request,
                    client,
                    config=cfg,
                    allowed=OFFICE_TOOLS,
                    context=CONTEXT,
                    first_session=day == 1,
                )
                verify_office(run / "trace" / f"turn-{day}.jsonl")
                return calls

            play_shifts(run, meta, submit)
    except BaseException:
        meta["status"] = "error"
        save(run / "manifest.json", meta)
        raise
    finally:
        save(run / "usage.json", summarize(run))
    save(run / "grade.json", grade(run))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("preview", "live", "replay", "control"))
    p.add_argument("run", type=Path)
    p.add_argument("--through", type=int, choices=DAYS, default=1)
    p.add_argument("--route", choices=("ark", "compatible"), default="ark")
    a = p.parse_args()
    run = a.run.resolve()
    if a.mode == "live":
        live(run, a.route)
    elif a.mode == "preview":
        start(run, "preview")
        for day in range(1, a.through + 1):
            advance(run, day)
    elif a.mode == "control":
        from .controls import control

        print(json.dumps(control(run), indent=2))
    else:
        from .grade import grade

        print(json.dumps(grade(run), indent=2))


if __name__ == "__main__":
    main()
