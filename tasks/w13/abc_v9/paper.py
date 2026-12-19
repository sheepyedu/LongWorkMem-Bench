"""Separate signed-off diagnostic after DSML text appeared. No replacement trials."""

import sys
import os
from pathlib import Path
from .live import verify, Single, Desk, session, NoTools, launch, config
from .worlds import read, write, sha, prompt, desk, records, alter, require, OUT

GROUPS = (1, 2, 4, 5)
ARMS = ("restore", "neutral", "twin", "full")
PAPER = """This is a one-turn paper exercise. There are no tools. Do not emit tool calls or code. Answer with the requested JSON directly, using null for unavailable entries. Do not count old plans as receipts.
"""


def task(d, arm):
    summary = d["summary"]
    require(
        not any(
            x.split(",")[1] in summary.upper().replace("‑", "-") for x in d["rows"]
        ),
        "unexpected key",
    )
    if arm == "full":
        return PAPER + prompt(d, "summary")
    charter = next(
        l.strip()
        for l in summary.splitlines()
        if l.strip().startswith("- Board charters")
    )
    charter = charter[: charter.index("Glen.", charter.index("Vale")) + 5]
    require(
        all(
            x not in charter for x in ("RR", "present", "absent", "companion", "retain")
        ),
        "leak",
    )
    raw = records(d["rows"])
    twin = records(alter(d["rows"], d["twin"]))
    # All three extracts padded to constant size independent of custody mix.
    doc = {
        "restore": raw,
        "twin": twin,
        "neutral": "record_id,closed_slip,shift,at_close\nZX-0192535,ZX-5190228,2,absent\nZX-3138839,ZX-1720337,2,present\nZX-5293201,ZX-9221103,2,present\nZX-6434921,ZX-3572911,2,absent",
    }[arm].ljust(180)
    require(len(doc.encode()) == 180, "length")
    return (
        PAPER
        + "Archived charter excerpt\n"
        + charter
        + "\n\nLedger\n"
        + doc
        + "\n\n"
        + desk(d["jobs"])
    )


def plan(ds):
    return dict(
        method=sha(Path(__file__).read_bytes()),
        protocol=sha((OUT / "paper.md").read_bytes()),
        order=[
            dict(group=g, arm=a, text=sha(task(ds[g], a)))
            for j, g in enumerate(GROUPS)
            for a in ARMS[j:] + ARMS[:j]
        ],
    )


def main():
    base, exe = map(Path, sys.argv[1:3])
    ds = read(OUT / "cases.json")
    require(config(base, exe, ds) == read(OUT / "plan.json"), "config")
    f = OUT / "paper-plan.json"
    if sys.argv[3] == "freeze":
        require(not f.exists(), "already frozen")
        write(f, plan(ds))
        return
    require(read(f) == plan(ds), "plan")
    for e in read(f)["order"]:
        tag = str(e["group"]) + "-" + e["arm"]
        path = base / "paper" / tag
        if path.exists():
            require((path / "result.json").exists(), "unclosed")
            continue
        text = task(ds[e["group"]], e["arm"])
        for p in ["data/home", "data/write", "cli", "view"]:
            (path / p).mkdir(parents=True)
        adapter = Desk(session(), path, qa=True)
        adapter.view = path / "view"
        gate = Single(os.environ["DEEPSEEK_API_KEY"], path, adapter)
        try:
            launch(NoTools(exe), gate, adapter, path / "cli", path, text, None)
            res = verify(path, text)
        except Exception as err:
            (path / "failure.txt").write_text(str(err))
            write(path / "result.json", dict(valid=False, error=type(err).__name__))
            print(tag, "interrupted", flush=True)
            break
        write(path / "result.json", res)
        print(tag, res["wire"][-1]["input"], flush=True)


if __name__ == "__main__":
    main()
