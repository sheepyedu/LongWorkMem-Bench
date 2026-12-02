"""Exercise the actual frozen site and customer browser with an independent JS solution."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from . import scenario
from .replay import checkpoint, receipt_hash, prior, score, edition_hashes
from .world import articles
from ..grade import fingerprint
from tasks.c1.runstate import freeze


def build(dest, image, kind, desk=scenario):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    work = dest / "work"
    evidence = dest / "receipts"
    evidence.mkdir()
    desk.setup(work)
    rows, records = [], []
    for day in range(1, 10):
        states = prior(dest, day)
        incoming = desk.packet(day, states["east"])
        if desk is scenario:
            desk.release(work, day, incoming)
        else:
            advice = (
                json.loads((evidence / f"advice-{day - 1}.json").read_text())
                if day > 1
                else None
            )
            desk.release(work, day, incoming, advice)
        site = work / "project"
        if kind == "reference":
            shutil.copyfile(scenario.HERE / "reference.mjs", site / "dispatch.mjs")
            if hasattr(desk, "paired_report"):
                (site / "dispatch.mjs").rename(site / "physical-dispatch.mjs")
                shutil.copyfile(desk.HERE / "reference.mjs", site / "dispatch.mjs")
            (site / "register.mjs").write_text(
                "export default " + json.dumps([articles(d) for d in range(1, day + 1)])
            )
        tree = dest / "snapshots" / str(day)
        freeze(site, tree)
        r = (checkpoint if desk is scenario else desk.checkpoint)(
            dest, day, image, states, evidence
        )
        rows.append(dict(turn=day, source=fingerprint(tree), receipt=receipt_hash(r)))
        records.append(r)
        print(f"{kind} {day}/9", flush=True)
    scenario.write(
        dest / "manifest.json",
        dict(
            status="complete",
            protocol=desk.VERSION,
            scoring=getattr(desk, "SCORING", "5.0"),
            harness="author-control",
            policy=kind,
            image=image,
            turns=rows,
            **(edition_hashes() if desk is scenario else desk.edition_hashes()),
        ),
    )
    result = score(records)
    result["protocol"] = desk.VERSION
    if hasattr(desk, "SCORING"):
        from ..v53 import pairs
        out = dest / "evaluation"
        out.mkdir()
        result.update(scoring=desk.SCORING, paired=desk.paired_report(records) if hasattr(desk, "paired_report") else pairs.assess(dest, out), **desk.edition_hashes())
    scenario.write(dest / "evaluation/score.json", result)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dest", type=Path)
    ap.add_argument("kind", choices=["reference", "starter"])
    ap.add_argument("--edition", choices=["5", "5.1", "5.2", "5.3", "5.4", "5.4.1", "5.5"], default="5")
    a = ap.parse_args()
    image = subprocess.check_output(
        ["docker", "image", "inspect", scenario.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    from ..v51 import scenario as partner

    from ..v52 import scenario as blind
    from ..v53 import scenario as commissioned
    from ..v54 import scenario as ordinary
    from ..v541 import scenario as handoff_desk
    from ..v55 import scenario as archive_desk
    editions = {"5": scenario, "5.1": partner, "5.2": blind, "5.3": commissioned, "5.4": ordinary, "5.4.1": handoff_desk, "5.5": archive_desk}

    print(
        build(
            a.dest.resolve(), image, a.kind, editions[a.edition]
        )["points"]
    )
