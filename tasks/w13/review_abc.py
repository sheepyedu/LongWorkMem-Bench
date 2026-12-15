"""Generate additional CF2 trials and publish both literal and reviewed B2."""

import argparse
import os
from pathlib import Path
from wallguard.abc_client import Claude, read_jsonl
from wallguard.experiment import contract, intervene, compact, load, save
from wallguard.session import replay, encode
from wallguard.scenario import make_session
from wallguard.measure import action_ok, metrics, pair
from wallguard.audit import wire, intent, require, safe
from equivalence import changes, CLAUSES


def review(base, src, dest, exe=None, plan=False):
    tree, _ = contract()
    run = load(src / (base.name + ".json"))
    original = run["summary"]
    run["literal_summary"] = original.copy()
    run["equivalence_rules"] = CLAUSES
    key = os.environ.pop("DEEPSEEK_API_KEY", None)
    for w in run["windows"]:
        label = w["round"]
        b = base / label / "B"
        for p, item, hits, bv in changes(tree, base, w):
            old = item["pair"]
            item["literal"] = dict(
                pair=old,
                cf=item["cf"],
                added_nodes=[k for k, h in hits.items() if h and not item["B2"][k]],
            )
            item["B2"] = hits
            if not bv or old["B2"]:
                continue
            pid = p["point_id"]
            cf = None
            if old["C"] == 0:
                branch = base / "review" / label / "CF2" / pid
                print(base.name, label, pid, "requires CF2", flush=True)
                if plan:
                    continue
                s = replay(make_session, load(b / "journal.json"))
                if not (branch / "seal.json").exists():
                    if not key or not exe:
                        raise ValueError("missing reviewed CF2")
                    branch.parent.mkdir(parents=True, exist_ok=True)
                    work = base / "review" / "cli"
                    work.mkdir(exist_ok=True)
                    v = intervene(
                        "CF2",
                        Claude(exe),
                        key,
                        work,
                        tree,
                        p,
                        s,
                        b,
                        None,
                        w["decision"],
                        hits,
                        branch,
                    )
                    save(branch / "seal.json", dict(**v, compressed=compact(branch)))
                v = load(branch / "seal.json")
                require(
                    set(v["excerpts"]) == {h["slice"] for h in hits.values() if h},
                    "CF2 slices",
                )
                require(not read_jsonl(branch / "tools.jsonl"), "unexpected CF2 tools")
                normalized = intent(v["action"])
                cf = int(action_ok(p, s, normalized))
                item["cf"] = {
                    **v,
                    "normalized_action": normalized,
                    "raw_result": v["result"],
                    "result": cf,
                    "prompt": (branch / "prompt.txt").read_text(),
                }
                w["wire"]["cf"][pid + "/review"] = wire(branch)
            item["pair"] = pair(
                base.name, p, old["A"], old["B1"], bv, old["C"], old["decision_id"], cf
            )
    if plan:
        return
    rows = [item["pair"] for w in run["windows"] for item in w["observations"]]
    original.update(metrics(rows))
    original["format_reviews"] = [
        v["pair"]["point_id"]
        for w in run["windows"]
        for v in w["observations"]
        if v["cf"] and "raw_result" in v["cf"]
    ]
    safe(encode(run), base.name)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest / (base.name + ".json"), run)
    (dest / (base.name + "-pairs.jsonl")).write_bytes(b"".join(map(encode, rows)))
    (dest / (base.name + "-literal.jsonl")).write_bytes(
        (src / (base.name + "-pairs.jsonl")).read_bytes()
    )
    print(original["totals"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("src", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--exe", type=Path)
    args = ap.parse_args()
    review(args.base.resolve(), args.src, args.dest, args.exe, args.plan)
