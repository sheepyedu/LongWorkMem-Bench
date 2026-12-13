"""Exercise the actual frozen site and customer browser with an independent JS solution."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from ..v55 import scenario as desk
from . import scenario
from .replay import receipt_hash, prior, score
from .world import articles
from ..grade import fingerprint
from tasks.c1.runstate import freeze


def build(dest, image, kind):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    work = dest / "work"
    evidence = dest / "receipts"
    evidence.mkdir()
    desk.setup(work)
    rows, records = [], []
    for day in range(1, 10):
        states = prior(dest, day)
        incoming = desk.packet(day, states["east"])
        advice = (
            json.loads((evidence / f"advice-{day - 1}.json").read_text())
            if day > 1
            else None
        )
        desk.release(work, day, incoming, advice)
        site = work / "project"
        if kind == "reference":
            shutil.copyfile(
                scenario.HERE / "reference.mjs", site / "physical-dispatch.mjs"
            )
            shutil.copyfile(desk.HERE / "reference.mjs", site / "dispatch.mjs")
            (site / "register.mjs").write_text(
                "export default " + json.dumps([articles(d) for d in range(1, day + 1)])
            )
        tree = dest / "snapshots" / str(day)
        freeze(site, tree)
        r = desk.checkpoint(dest, day, image, states, evidence)
        rows.append(dict(turn=day, source=fingerprint(tree), receipt=receipt_hash(r)))
        records.append(r)
        print(f"{kind} {day}/9", flush=True)
    scenario.write(
        dest / "manifest.json",
        dict(
            status="complete",
            protocol=desk.VERSION,
            scoring=desk.SCORING,
            harness="author-control",
            policy=kind,
            image=image,
            turns=rows,
            **desk.edition_hashes(),
        ),
    )
    result = score(records)
    (dest / "evaluation").mkdir()
    result.update(
        protocol=desk.VERSION,
        scoring=desk.SCORING,
        paired=desk.paired_report(records),
        **desk.edition_hashes(),
    )
    scenario.write(dest / "evaluation/score.json", result)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dest", type=Path)
    ap.add_argument("kind", choices=["reference", "starter"])
    ap.add_argument("--edition", choices=["5.5"], default="5.5")
    a = ap.parse_args()
    image = subprocess.check_output(
        ["docker", "image", "inspect", scenario.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    print(build(a.dest.resolve(), image, a.kind)["points"])
