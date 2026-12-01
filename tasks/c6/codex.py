"""Run the HarborStore participant in a native Codex thread."""
import argparse
import hashlib
from pathlib import Path
import subprocess

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from .control_desk import prepare
from .legacy import build
from .materials import HERE, MATERIAL, SCORING, inventory, write
from .run import CONTEXT, TOOLS, active_desk, dispatch, now
from .runtime import IMAGE, container
from .scenario import init, seal
from .tickets import TICKETS


def run(root, source=None, provider_url=None, effort="low"):
    from .linux_timing import EDITION
    model = "gpt-6.1-terra"
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    cli = subprocess.check_output(["codex", "--version"], text=True).strip()
    if source is None:
        init(root)
        build(root / "work", image)
        condition = {}
        shifts = range(1, len(TICKETS) + 1)
    else:
        import json
        parent = json.loads((source / "manifest.json").read_bytes())
        if (parent.get("harness"), parent.get("cli"), parent.get("effort")) != (
            "codex-app-server", cli, effort
        ):
            raise ValueError("Control requires the same native Codex version and effort")
        if parent.get("scoring") != EDITION:
            raise ValueError("Use a Linux-edition predecessor")
        condition = prepare(root, source, image, model)
        shifts = [9]

    work = root / "work"
    listing = {}
    for path in sorted(work.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                listing[str(path.relative_to(work))] = hashlib.file_digest(stream, "sha256").hexdigest()
    public = root / "public-files.json"
    write(public, listing)
    write(root / "inventory.json", inventory(work))
    manifest = dict(material=MATERIAL, scoring=EDITION, image=image, model=model,
                    harness="codex-app-server", cli=cli, effort=effort, turns=[],
                    handover="harbor-freeze/2", tool_edition="harbor-tools/2",
                    checkout_sha256=hashlib.sha256(public.read_bytes()).hexdigest(),
                    revision=subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                     cwd=HERE, text=True).strip(),
                    status="running", started_at=now(), **condition)
    write(root / "manifest.json", manifest)
    (work / "target").mkdir(exist_ok=True)
    specs = [{**spec, "name": "harbor_" + spec["name"]} for spec in TOOLS]
    try:
        with Client(root, model, effort, provider_url=provider_url, single_agent=True) as client:
            manifest["session"] = client.start(CONTEXT, specs, language="en")
            write(root / "manifest.json", manifest)
            with container(work, image) as primary:
                for shift in shifts:
                    with active_desk(work, image, primary, shift) as desk:
                        prompt = f"Shift {shift}. Open tickets/{shift:02}.txt. Complete the requested handover."
                        (root / "trace" / f"prompt-{shift}.txt").write_text(prompt)

                        def call(name, args):
                            return dispatch(root, shift, desk, name.removeprefix("harbor_"), args)

                        answer, usage = client.turn(shift, prompt, call)
                        if recorded_turn(root, shift, client.thread, prompt, client.specs) != answer:
                            raise ValueError(f"Transcript differs at shift {shift}")
                        submitted = (root / "trace" / f"submitted-{shift}").exists()
                        if not submitted:
                            subprocess.run(["docker", "pause", desk], check=True)
                        receipt = seal(root, shift)
                        subprocess.run(["docker", "unpause", desk], check=True)
                        manifest["turns"].append(dict(shift=shift, attempts=[shift], receipt=receipt,
                                                      session_usage_total=usage, explicit_submit=submitted,
                                                      at=now()))
                        write(root / "manifest.json", manifest)
        write(root / "usage.json", native_usage(root, manifest))
        manifest["status"] = "complete"
    except BaseException:
        manifest["status"] = "error"
        raise
    finally:
        manifest["ended_at"] = now()
        write(root / "manifest.json", manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--s9-from", type=Path)
    parser.add_argument("--provider-url", help="Codex Responses API base URL")
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="low")
    args = parser.parse_args()
    run(args.root.resolve(), args.s9_from.resolve() if args.s9_from else None,
        args.provider_url, args.effort)
