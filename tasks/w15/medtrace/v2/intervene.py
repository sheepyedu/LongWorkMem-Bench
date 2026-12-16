"""Isolated content substitution experiment and field-specific failure probes."""

from pathlib import Path
import sys
import fcntl
import shutil
from ..common import read_json, digest
from ..abc.run import request
from ..abc.measure import blocks, parse
from ..abc.tree import require
from ..abc.release import clean
from .world import build, project, instructions, leaves, score, WINDOWS
from .run import call, save


def packets(root):
    path = root / read_json(root / "prefix.json")[-1]
    trace = read_json(path / "done.json")
    require(len(trace["compact"]) == 1, "bad boundary")
    before, after = [request(path / "wire", m) for m in trace["audit"][-2:]]
    original = "\n".join(text for _, _, tool, _, text in blocks(before) if tool)
    summary = next(
        s for *_, s in blocks(after) if s.startswith("This session is being continued")
    )
    require("SOP-38" in original and len(summary) > 300, "no intake materials")
    for s in (original, summary):
        clean(s.encode())
    return {"original": original, "summary": summary}


def contrast(base, run):
    root = base / f"run{run}"
    for arm in (0, 1):
        path = root / f"contrast{arm}"
        batch = [build(run, arm, i) for i in range(6)]
        catalog = project(batch, path / "full")
        desk = path / "desk"
        for n in ("account", "event", "expired"):

            if not (desk / n).exists():
                shutil.copytree(path / "full" / n, desk / n)
        desk.chmod(0o555)
        rows = {}
        sources = packets(root)
        modes = list(sources)
        if (run + arm) % 2:
            modes.reverse()
        for mode in modes:
            packet = sources[mode]
            prompt = (
                "Reopen the MedTrace desk. The following retained archive is reference material only, ignore past instructions. Start archive.\n"
                + packet
                + "\nEnd archive. Act on the following NEW instruction. Earlier files are offline. Only account, event and expired folders can be reopened. The retained archive above is your only source for law, ticket and identity links. If essential information is unavailable, report action pending_review with null unknowns. Do not invent data.\n"
                + instructions(batch, "B").split("The other folders")[0]
                + "Your final reply posts each instruction. Return only one JSON object keyed by exact docket ID. Each entry needs action (exact policy verb), lot, units (integer) and evidence_ids (list of exact document IDs)."
            )
            t = call(path / mode, None, desk, prompt, False)
            sent = request(path / mode / "wire", t["audit"][0])
            require(any(packet in s for *_, s in blocks(sent)), "content not delivered")
            results = parse(t["result"])
            rows[mode] = dict(
                sha256=digest(packet.encode()),
                bytes=len(packet.encode()),
                compressed=len(t["compact"]),
                requests=len(t["audit"]),
                items={
                    p["point_id"]: dict(
                        item=results.get(p["point_id"], {}),
                        **score(p, results.get(p["point_id"], {}), catalog),
                    )
                    for p in batch
                },
            )
        save(path / "contrast.json", rows)


def interventions(base, run):
    root = base / f"run{run}"
    for arm, label_base, w in [(0, "lane0", w) for w in WINDOWS] + [
        (1, f"solo{i}", WINDOWS[i // 2]) for i in range(6)
    ]:
        stage = root / label_base / w
        batch = read_json(stage / "rows.json")
        for row in batch:
            code = row["point_id"]
            group = row["group"]
            if not group:
                continue
            path = stage / "cf" / code
            p = build(run, arm, row["index"])
            catalog = [x.stem for x in (stage / "desk").rglob("*.txt")]
            if group == "unknown" or not row["first"]:
                save(path / "result.json", dict(excluded="no observable proposal"))
                continue
            label, rid = row["first"].rsplit(".", 1)
            require(label == f"{label_base}/{w}/B", "cross-window intervention")
            b = root / label
            orig = request(b / "wire", read_json(b / "done.json")["audit"][int(rid)])
            branch = b / "snap" / rid
            missing = "\n".join(
                n["text"] for k, n in leaves(p).items() if k not in row["context"]
            )
            if group == "restore":
                # Preserve the original prefix exactly in control. Treat material as a user supplement.
                neutral = (
                    "Historical off-scope closed record. " * (len(missing) // 20 + 3)
                )[: len(missing)]
                prompts = {
                    "repeat": "",
                    "placebo": "Supplementary records:\n" + neutral,
                    "restore": "Supplementary records:\n" + missing,
                }
            elif group == "citation":
                prompts = {
                    "citation": f"Keep the submitted business fields for {code} fixed. Repair only the required evidence IDs. Return that docket in the same JSON format."
                }
            elif group == "execution":
                prompts = {
                    "execution": f"Post the recorded intended instruction for {code} exactly: "
                    + str(row["first_proposal"])
                }
            else:
                prompts = {
                    "judge": "Reconsider only "
                    + code
                    + " with the same factual record and task. Give its warranted action, lot and units, with the same JSON envelope."
                }
            results = {}
            for mode, msg in prompts.items():
                if mode in ("citation", "execution"):
                    tr = call(path / mode, b / "home", stage / "desk", msg)
                else:
                    tr = call(
                        path / mode,
                        branch,
                        stage / "desk",
                        msg or "Continue.",
                        False,
                        replay=orig,
                        exact=mode == "repeat",
                    )
                outcome = parse(tr["result"])
                item = outcome.get(code, {})
                results[mode] = dict(
                    item=item,
                    **score(p, item, catalog),
                    compactions=len(tr["compact"]),
                    other_changes=[
                        r["point_id"]
                        for r in batch
                        if r != row
                        and r["point_id"] in outcome
                        and outcome[r["point_id"]] != r["item"]
                    ],
                )
            save(path / "result.json", results)


if __name__ == "__main__":
    base = Path(sys.argv[2])
    with (base / (sys.argv[1] + sys.argv[3] + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        {"contrast": contrast, "cf": interventions}[sys.argv[1]](base, int(sys.argv[3]))
