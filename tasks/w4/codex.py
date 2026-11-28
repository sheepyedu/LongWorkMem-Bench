"""Run the joint station bulletins with native Codex and the W4 office tools."""

import argparse
import subprocess
from pathlib import Path

from tasks.codex_client import Client
from tasks.codex_trace import native_usage
from tasks.w1.runstate import freeze, prepare
from . import office
from .grade import grade
from .pilot import QUOTA_CONTEXT, boundary, now, save
from .quota import world
from .scenario import ROUNDS
from .visibility import await_inbox


def run(dest, model, effort, edition="4.3.1"):
    clearing = edition == "4.6"
    legacy = clearing or edition == "4.5"
    schedules = legacy or edition == "4.4"
    image = subprocess.check_output(
        ["docker", "image", "inspect", "longworkmem-release:1", "-f", "{{.Id}}"],
        text=True,
    ).strip()
    work = prepare(dest)
    world.initialize(
        work,
        clarified=True,
        promise=True,
        mixed=True,
        renewal_note=True,
        schedules=schedules,
        legacy=legacy,
        clearing=clearing,
    )
    specs = [{**s, "name": "office_" + s["name"]} for s in office.TOOLS]
    meta = dict(
        protocol="w4-release-v4",
        release_revision=edition,
        seed=17217,
        variant="A",
        harness="codex-app-server",
        model=model,
        effort=effort,
        limit=None,
        image=image,
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True
        ).strip(),
        cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
        status="running",
        start=now(),
        inbox_visibility=[],
        turns=[],
    )
    save(dest / "manifest.json", meta)
    try:
        meta["isolation"] = boundary(dest, image)
        with Client(dest, model, effort) as client:
            meta["session"] = client.start(QUOTA_CONTEXT, specs)
            for t in ROUNDS:
                prompt = world.release(
                    work,
                    t,
                    promise=True,
                    mixed=True,
                    schedules=schedules,
                    legacy=legacy,
                    clearing=clearing,
                )
                meta["inbox_visibility"].append(await_inbox(dest, t, image, mixed=True))
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)

                def dispatch(name, args):
                    return office.invoke(
                        dest, t, image, name.removeprefix("office_"), args
                    )

                client.turn(t, prompt, dispatch)
                freeze(dest, t, rounds=ROUNDS)
                meta["turns"].append(dict(turn=t, attempts=[t], end=now()))
                save(dest / "manifest.json", meta)
                print(f"R{t}/12 complete", flush=True)
        meta["status"] = "complete"
    except BaseException:
        meta["status"] = "error"
        raise
    finally:
        meta["end"] = now()
        save(dest / "manifest.json", meta)
    save(dest / "grade.json", grade(dest))
    save(dest / "usage.json", native_usage(dest, meta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--effort", default="low", choices=("low", "medium", "high"))
    parser.add_argument(
        "--edition", choices=("4.3.1", "4.4", "4.5", "4.6"), default="4.3.1"
    )
    args = parser.parse_args()
    run(args.dest.resolve(), args.model, args.effort, args.edition)
