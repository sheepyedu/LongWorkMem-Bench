"""Advance and freeze one W5 session; preview or replay without a provider."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid

from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, OFFICE_TOOLS, MODEL, URL
from tasks.w1.office import IMAGE, shell
from tasks.w1.review import summarize
from tasks.w1.runstate import prepare, freeze
from .case import DAYS, MATERIAL, SCORING, PROMPTS
from .desk import payments, filing
from .materials import release, table


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def inventory(root):
    return {
        f.relative_to(root).as_posix(): sha256(f.read_bytes()).hexdigest()
        for f in sorted(root.rglob("*"))
        if f.is_file()
    }


def start(run, mode, image, *, material=MATERIAL, scoring=SCORING):
    prepare(run)
    meta = dict(
        task="W5",
        instance=f"{PUBLIC_SEED}/{PUBLIC_VARIANT}",
        material=material,
        scoring=scoring,
        mode=mode,
        image=image,
        session=str(uuid.uuid4()),
        status="running",
        request_limit=None,
        turns=[],
    )
    save(run / "manifest.json", meta)
    return meta


def advance(run, t):
    work = run / "work"
    release(work, t)
    day = work / "inbox" / f"shift-{t:02}"
    if t in (5, 8):
        receipt, entries = filing(run, 4 if t == 5 else 7)
        table(
            day / "Vault intake receipt.csv",
            "receipt,distinct accepted customer rows",
            [(receipt, len(entries))],
        )
    if t == 7:
        returns = payments(run)
        columns = "folio,receipt,beneficiary,requested,posted,status"
        table(
            day / "Cashier return.csv",
            columns,
            ([r[c] for c in columns.split(",")] for r in returns),
        )


def seal(run, meta, t, calls, days=DAYS):
    freeze(run, t, rounds=days)
    meta["turns"].append(
        dict(
            turn=t,
            upstream_calls=calls,
            outputs=inventory(run / "snapshots" / str(t)),
            mail=inventory(run / "mail" / str(t)),
        )
    )
    meta["status"] = "complete" if t == days[-1] else "running"
    save(run / "manifest.json", meta)


def verify(run, material=MATERIAL, scoring=SCORING, days=DAYS):
    meta = json.loads((run / "manifest.json").read_text())
    if (meta["material"], meta["scoring"], meta["status"]) != (
        material,
        scoring,
        "complete",
    ) or [r["turn"] for r in meta["turns"]] != list(days):
        raise ValueError("Expected a complete W5 run for the selected edition")
    for turn in meta["turns"]:
        t = str(turn["turn"])
        if (
            inventory(run / "snapshots" / t) != turn["outputs"]
            or inventory(run / "mail" / t) != turn["mail"]
            or not (run / "snapshots" / t).is_dir()
        ):
            raise ValueError("Frozen evidence changed at shift " + t)
    return meta


GPT_MODELS = ("gpt-6.1-terra", "gpt-6.1-sol")
CONTEXT = "Operate the North Reach subscription office. Read input/Controller/Operating-charter.md. Use the office tools. Preserve your working notes across shifts."


def play_shifts(run, meta, submit, *, group=False, stop_after=None):
    from .group import ledger
    from .group.desk import advance as group_advance

    days = ledger.DAYS if group else DAYS
    prompts = ledger.PROMPTS if group else PROMPTS
    if stop_after is not None and not 1 <= stop_after <= len(days):
        raise ValueError("W5 shift limit is out of range")
    for t in days[:stop_after]:
        prompt = prompts[t - 1]
        (group_advance if group else advance)(run, t)
        health = shell(
            run / "work",
            f"test -r input/Controller/Operating-charter.md && test -d inbox/shift-{t:02} && test -w out && test ! -e ../manifest.json",
            "docker",
            image=meta["image"],
            check_runtime=True,
        )
        if health["status"]:
            raise RuntimeError("W5 drive visibility check failed")
        (run / "trace" / f"prompt-{t}.txt").write_text(prompt)
        seal(run, meta, t, submit(t, prompt), days)
    if meta["status"] != "complete":
        meta["status"] = "short"
        save(run / "manifest.json", meta)


def live(run, group=False, model=MODEL):
    from .group import ledger

    if model in GPT_MODELS:
        key = os.environ["OPENAI_API_KEY"]
        url = os.environ["OPENAI_BASE_URL"].rstrip("/") + "/chat/completions"
    else:
        key = os.environ["ARK_API_KEY"]
        url = URL
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    meta = start(
        run,
        "Claude Code",
        image,
        material=ledger.MATERIAL if group else MATERIAL,
        scoring=ledger.SCORING if group else SCORING,
    )
    meta["model"] = model
    meta["reasoning_effort"] = "low" if model in GPT_MODELS else "provider default"
    try:
        meta["cli"] = subprocess.check_output(
            ["claude", "--version"], text=True
        ).strip()
        save(run / "manifest.json", meta)
        with (
            TemporaryDirectory() as tmp,
            Gateway(
                key,
                run,
                model=model,
                url=url,
                allowed=OFFICE_TOOLS,
                timeout=600,
                private_markers=(
                    "tasks.w5.grade",
                    "tasks/w5/grade",
                    "tasks.w5.group.grade",
                    "tasks/w5/group/grade",
                    "w5-group-score/",
                    "w5-quarter-score/",
                ),
            ) as gw,
        ):
            client = Path(tmp)
            (client / "desk").mkdir()

            def submit(t, prompt):
                config = {
                    "mcpServers": {
                        "office": {
                            "command": sys.executable,
                            "args": [
                                "-m",
                                "tasks.w5.group.office" if group else "tasks.w1.office",
                                str(run),
                                str(t),
                                "docker",
                            ],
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
                return run_claude(
                    run,
                    t,
                    gw,
                    meta["session"],
                    prompt,
                    client,
                    config=config,
                    context=CONTEXT,
                    allowed=OFFICE_TOOLS,
                    first_session=t == 1,
                )

            play_shifts(run, meta, submit, group=group)
    except BaseException:
        meta["status"] = "error"
        save(run / "manifest.json", meta)
        raise
    finally:
        usage = summarize(run)
        usage["request_limit"] = meta["request_limit"]
        usage["provider_charge_usd"] = (
            None  # The upstream usage receipt contains token counts only.
        )
        save(run / "usage.json", usage)
    if group:
        from .group.grade import replay
    else:
        from .grade import replay

    save(run / "grade.json", replay(run))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("live", "preview", "replay", "review"))
    parser.add_argument("run", type=Path)
    parser.add_argument("--through", type=int, choices=range(1, 13), default=1)
    parser.add_argument("--edition", choices=("group", "legacy"), default="group")
    parser.add_argument("--model", choices=(MODEL, *GPT_MODELS), default=MODEL)
    args = parser.parse_args()
    run = args.run.resolve()
    if args.mode == "live":
        live(run, group=args.edition == "group", model=args.model)
    elif args.mode == "preview":
        from .group.desk import advance as group_advance

        if args.edition == "legacy" and args.through > 8:
            parser.error("Legacy W5 ends after eight shifts")
        prepare(run)
        for t in range(1, args.through + 1):
            (group_advance if args.edition == "group" else advance)(run, t)
        print(run / "work")
    else:
        from .grade import replay

        if json.loads((run / "manifest.json").read_text())["material"] != "w5-en/1":
            from .group.grade import replay
        if args.mode == "review":
            from .group.grade import replay as review_group

            print(json.dumps(review_group(run, reviewed=True), indent=2))
        else:
            print(json.dumps(replay(run), indent=2))


if __name__ == "__main__":
    main()
