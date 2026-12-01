"""Run the HarborStore participant in a native Codex thread."""
import argparse
from pathlib import Path
import subprocess

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from .control_desk import prepare
from .budget import WallBudget, WallTimeLimit, grade_expired
from .materials import HERE, write
from .run import CONTEXT, TOOLS, active_desk, dispatch, now, prepare_checkout
from .runtime import IMAGE, container
from .scenario import init, release, seal
from .tickets import TICKETS
from tasks.protocol import C6_LINUX_MATERIAL
from .snapshot import HANDOVER
from .probes import PROBE_EDITION


def run(root, source=None, provider_url=None, effort="low", calibration=None):
    started_at = now()
    budget = WallBudget(started_at)
    from .linux_timing import EDITION
    model = "gpt-6.1-terra"
    image = subprocess.check_output(
        ["docker", "image", "inspect", IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    cli = subprocess.check_output(["codex", "--version"], text=True).strip()
    if source is None:
        init(root,C6_LINUX_MATERIAL)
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
    manifest = dict(material=condition.get("source_material",C6_LINUX_MATERIAL), scoring=EDITION, image=image, model=model,
                    harness="codex-app-server", cli=cli, effort=effort, turns=[],
                    probes=condition.get("source_probes",PROBE_EDITION), handover=HANDOVER, tool_edition="harbor-tools/2",
                    checkout_sha256=None,
                    revision=subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                     cwd=HERE, text=True).strip(),
                    status="running", started_at=started_at, budget=budget.record, **condition)
    write(root / "manifest.json", manifest)
    specs = [{**spec, "name": "harbor_" + spec["name"]} for spec in TOOLS]
    try:
        with budget.timer():
            prepare_checkout(root, image, source is None, manifest)
        with budget.open(Client(root, model, effort, provider_url=provider_url, single_agent=True)) as client:
            with budget.timer():
                manifest["session"] = client.start(CONTEXT, specs, language="en")
            write(root / "manifest.json", manifest)
            with budget.open(container(work, image)) as primary:
                for shift in shifts:
                    budget.check()
                    if shift != shifts[0]:
                        release(root, shift)
                    with budget.open(active_desk(work, image, primary, shift)) as desk:
                        prompt = f"Shift {shift}. Open tickets/{shift:02}.txt. Complete the requested handover."
                        (root / "trace" / f"prompt-{shift}.txt").write_text(prompt)

                        def call(name, args):
                            return dispatch(root, shift, desk, name.removeprefix("harbor_"), args)

                        with budget.turn(root, manifest, shift, desk):
                            answer, usage = client.turn(shift, prompt, call)
                        submitted = (root / "trace" / f"submitted-{shift}").exists()
                        if recorded_turn(root, shift, client.thread, prompt, client.specs) != answer:
                            raise ValueError(f"Transcript differs at shift {shift}")
                        receipt = seal(root, shift, release_next=False, desk=desk)
                        manifest["turns"].append(dict(shift=shift, attempts=[shift], receipt=receipt,
                                                      session_usage_total=usage, explicit_submit=submitted,
                                                      at=now()))
                        write(root / "manifest.json", manifest)
        write(root / "usage.json", native_usage(root, manifest))
        manifest["status"] = "complete"
    except WallTimeLimit:
        manifest["status"] = "wall_time_limit"
        manifest["budget"].setdefault("enforced_at", now())
    except BaseException:
        manifest["status"] = "error"
        raise
    finally:
        manifest["ended_at"] = now()
        write(root / "manifest.json", manifest)
    if manifest["status"] == "wall_time_limit":
        grade_expired(root, manifest, calibration)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--s9-from", type=Path)
    parser.add_argument("--provider-url", help="Codex Responses API base URL")
    parser.add_argument("--calibration", type=Path, help="Linux reference for automatic deadline grading")
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="low")
    args = parser.parse_args()
    run(args.root.resolve(), args.s9_from.resolve() if args.s9_from else None,
        args.provider_url, args.effort, args.calibration)
