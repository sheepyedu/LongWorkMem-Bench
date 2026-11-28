"""Run the customer-migration calendar desk in one native Codex thread."""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
import subprocess

from tasks.codex_bench import native_usage, recorded_turn
from tasks.codex_client import Client
from tasks.c1.runstate import freeze
from tasks.c2 import pilot
from tasks.c2.scenario import write
from tasks.c2.subscriber import receipts
from . import runner as customer_edition
from tasks.c2.evolution.grade import grade


def timestamp():
    return datetime.now(UTC).isoformat()


def run(dest, model, effort, edition=customer_edition):
    image = subprocess.check_output(
        ["docker", "image", "inspect", "longworkmem-calendar:1", "-f", "{{.Id}}"],
        text=True,
    ).strip()
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    trace = dest / "trace"
    trace.mkdir()
    work = dest / "work"
    edition.setup(work)
    tools = [{**s, "name": "calendar_" + s["name"]} for s in edition.TOOLS]
    meta = dict(harness="codex-app-server", model=model, effort=effort,
                seed=17217, variant="A", protocol=edition.VERSION,
                material_revision=edition.MATERIAL_REVISION,
                scoring_revision=edition.SCORING_REVISION, image=image,
                start=timestamp(), turns=[], status="running", limit=None,
                cli=subprocess.check_output(["codex", "--version"], text=True).strip(),
                git=subprocess.check_output(["git", "rev-parse", "HEAD"],
                                            cwd=Path(__file__).parent, text=True).strip())
    write(dest / "manifest.json", meta)
    try:
        with Client(dest, model, effort) as client:
            meta["session"] = client.start(pilot.CONTEXT, tools)
            for t in range(1, len(edition.PROMPTS) + 1):
                prompt = edition.release(dest, t)
                (trace / f"prompt-{t}.txt").write_text(prompt)

                def call(name, args):
                    result = pilot.dispatch(dest, t, image, edition,
                                            name.removeprefix("calendar_"), args)
                    text = result["content"][0]["text"]
                    if result.get("isError"):
                        raise ValueError(text)
                    return json.loads(text)

                answer, usage = client.turn(t, prompt, call)
                omissions = freeze(work, dest / "snapshots" / str(t))
                write(dest / "receipts" / f"{t}.json",
                      {ch: receipts(dest, ch, edition.CHANNELS) for ch in edition.CHANNELS})
                meta["turns"].append(dict(turn=t, attempts=[t], omissions=omissions,
                                          session_usage_total=usage))
                write(dest / "manifest.json", meta)
                if recorded_turn(dest, t, client.thread, prompt, client.specs) != answer:
                    raise ValueError(f"Transcript differs at turn {t}")
                print(f"C2 {t}/{len(edition.PROMPTS)}", flush=True)
        meta["status"] = "complete"
    except BaseException as exc:
        meta.update(status="error", error=str(exc))
        raise
    finally:
        meta["end"] = timestamp()
        write(dest / "manifest.json", meta)
    write(dest / "usage.json", native_usage(dest, meta))
    result = grade(dest)
    write(dest / "grade.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--model", default="gpt-6.1-terra")
    parser.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    parser.add_argument("--edition", choices=["cohorts", "inherited","routing","amendment","spool","recovery","lineage","duty","cutover"], default="cohorts")
    args = parser.parse_args()
    from tasks.c2.inherited import runner as inherited
    from tasks.c2.routing import runner as routing
    from tasks.c2.amendment import runner as amendment
    from tasks.c2.spool import runner as spool
    from tasks.c2.spool.recovery import runner as recovery
    from tasks.c2.lineage import runner as lineage
    from tasks.c2.lineage.dispatch import runner as duty
    from tasks.c2.cutover import runner as cutover
    edition = {"cutover":cutover,"duty":duty,"lineage":lineage,"recovery":recovery,"spool":spool,"amendment":amendment,"cohorts":customer_edition,"inherited":inherited,"routing":routing}[args.edition]
    print(run(args.dest.resolve(), args.model, args.effort, edition)["total"])
