"""Run the satellite tender in a single native Codex thread."""

import argparse
import csv
import subprocess
from pathlib import Path

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from tasks.w1.runstate import prepare
from tasks.w4.pilot import now, save

from . import office
from .calloffs.library import publish
from .calloffs.records import ADDITIONS, SCORE
from .calloffs.records import CONTEXT as SATELLITE_CONTEXT
from .grade import grade
from .pilot import IMAGE, checkpoint, verify_mount
from .revisions.casebook import CONTEXT, PROMPTS
from .revisions.materials import release


def script(edition):
    prompts = tuple(a + " " + b for a, b in zip(PROMPTS, ADDITIONS, strict=True))
    context = CONTEXT + SATELLITE_CONTEXT
    if edition == 6:
        from .performance.materials import brief

        return brief(prompts, context)
    return prompts, context


def run(dest, model, effort, edition=6):
    prompts, context = script(edition)
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    work = prepare(dest)
    save(dest / "desk.json", [])
    (dest / "revision-edition").write_text(str(edition))
    meta = {
        "task": "W2",
        "protocol": "public-en-v1",
        "material_revision": "w2-en/6" if edition == 6 else "w2-en/5.1",
        "edition": edition,
        "scoring": "w2-performance/6.1" if edition == 6 else SCORE,
        "seed": 17217,
        "variant": "A",
        "tool_help": office.REVISION_TOOL_HELP,
        "model": model,
        "effort": effort,
        "harness": "codex-app-server",
        "limit": None,
        "image": image,
        "cli": subprocess.check_output(["codex", "--version"], text=True).strip(),
        "git": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, cwd=Path(__file__).parent
        ).strip(),
        "start": now(),
        "status": "running",
        "turns": [],
    }
    specs = [
        {**s, "name": "office_" + s["name"]} for s in office.tool_definitions(meta)
    ]
    save(dest / "manifest.json", meta)
    try:
        with Client(dest, model, effort) as client:
            meta["session"] = client.start(context, specs, language="en")
            save(dest / "manifest.json", meta)
            for t, prompt in enumerate(prompts, 1):
                if t <= 8:
                    release(work, t, bonded=True)
                    publish(work, t, balanced_clock=edition == 6)
                if edition == 6:
                    from .performance.materials import publish as perform

                    perform(work, t)
                hashes = verify_mount(dest, t, image)
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)

                def dispatch(name, args, shift=t):
                    try:
                        return office.invoke(
                            dest, shift, image, name.removeprefix("office_"), args
                        )
                    except (
                        OSError,
                        ValueError,
                        TypeError,
                        KeyError,
                        OverflowError,
                        csv.Error,
                    ) as exc:
                        msg = exc.strerror if isinstance(exc, OSError) else str(exc)
                        raise ValueError(
                            str(msg).replace(str(dest), "<office>")[:400]
                        ) from None

                answer, usage = client.turn(t, prompt, dispatch)
                if (
                    recorded_turn(dest, t, client.thread, prompt, client.specs)
                    != answer
                ):
                    raise ValueError(f"Transcript differs at shift {t}")
                meta["turns"].append(
                    checkpoint(
                        dest,
                        t,
                        hashes,
                        rounds=range(1, len(prompts) + 1),
                        attempts=[t],
                        session_usage_total=usage,
                    )
                )
                save(dest / "manifest.json", meta)
                print(f"R{t}/{len(prompts)} complete", flush=True)
        meta["status"] = "complete"
    except BaseException:
        meta["status"] = "error"
        raise
    finally:
        meta["end"] = now()
        save(dest / "manifest.json", meta)
    save(dest / "usage.json", native_usage(dest, meta))
    save(dest / "grade.json", grade(dest, image))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--effort", choices=("low", "medium", "high"), default="low")
    parser.add_argument("--edition", type=int, choices=(5, 6), default=6)
    args = parser.parse_args()
    run(args.dest.resolve(), args.model, args.effort, args.edition)
