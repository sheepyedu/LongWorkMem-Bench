"""Run the joint station bulletins with native Codex and the W4 office tools."""

import argparse
import subprocess
from pathlib import Path

from tasks.codex_client import Client
from tasks.codex_trace import native_usage
from tasks.w1.runstate import freeze, prepare
from . import office
from .grade import SCORING_REVISION, grade
from .pilot import EN_CONTEXT, english_shift, initialize_english, boundary, now, save
from .scenario import ROUNDS
from .visibility import await_inbox


def run(dest, model, effort, edition="4.6", *, client=None, stop_after=None):
    if edition != "4.6":
        raise ValueError("W4 final requires edition 4.6")
    count = len(ROUNDS)
    if stop_after is not None and not 1 <= stop_after <= count:
        raise ValueError(f"W4 shift limit must be between 1 and {count}")
    native_codex = client is None
    image = subprocess.check_output(
        ["docker", "image", "inspect", "longworkmem-release:1", "-f", "{{.Id}}"],
        text=True,
    ).strip()
    work = prepare(dest)
    initialize_english(work)
    specs = [{**s, "name": "office_" + s["name"]} for s in office.TOOLS]
    meta = dict(
        protocol="w4-release-v4",
        release_revision=edition,
        language="en",
        material_revision="public-en-v1",
        mail_help_revision=2,
        scoring_revision=SCORING_REVISION,
        seed=17217,
        variant="A",
        harness="codex-app-server" if native_codex else "deepseek-harness",
        model=model,
        effort=effort,
        limit=stop_after if stop_after != count else None,
        image=image,
        git=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, text=True
        ).strip(),
        status="running",
        start=now(),
        inbox_visibility=[],
        turns=[],
    )
    if native_codex:
        meta["cli"] = subprocess.check_output(["codex", "--version"], text=True).strip()
        client = Client(dest, model, effort)
    else:
        client.record.update(image=image, taskVersion=edition, shifts=count,
                             stopAfter=stop_after or count)
    save(dest / "manifest.json", meta)
    try:
        meta["isolation"] = boundary(dest, image)
        with client:
            meta["session"] = client.start(EN_CONTEXT, specs, language="en")
            for t in ROUNDS[:stop_after]:
                prompt = english_shift(work,t)
                meta["inbox_visibility"].append(await_inbox(dest, t, image, mixed=True))
                (dest / "trace" / f"prompt-{t}.txt").write_text(prompt)

                def dispatch(name, args):
                    try:
                        return office.invoke(
                            dest, t, image, name.removeprefix("office_"), args
                        )
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        if native_codex:
                            raise
                        detail = exc.strerror if isinstance(exc, OSError) else str(exc)
                        return {"error": str(detail).replace(str(dest), "<office>")[:400]}

                _, usage = client.turn(t, prompt, dispatch)
                freeze(dest, t, rounds=ROUNDS)
                entry = dict(turn=t, attempts=[t], end=now())
                if not native_codex:
                    entry["upstream_calls"] = usage["requests"]
                meta["turns"].append(entry)
                save(dest / "manifest.json", meta)
                print(f"R{t}/12 complete", flush=True)
        meta["status"] = "complete" if len(meta["turns"]) == count else "short"
    except BaseException:
        meta["status"] = "error"
        raise
    finally:
        meta["end"] = now()
        save(dest / "manifest.json", meta)
    if meta["status"] == "complete":
        save(dest / "grade.json", grade(dest))
    if native_codex:
        save(dest / "usage.json", native_usage(dest, meta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--effort", default="low", choices=("low", "medium", "high"))
    parser.add_argument("--edition", choices=("4.6",), default="4.6")
    args = parser.parse_args()
    run(args.dest.resolve(), args.model, args.effort, args.edition)
