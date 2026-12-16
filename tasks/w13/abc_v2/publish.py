"""Resolve, verify and render the W13 pilot. Use --raw only on the trial host."""

import argparse
import json
from pathlib import Path
from .audit import run_report, aggregate
from .cases import dataset, truth, FAMILIES, protected, sha
from .runner import HERE
from wallguard.audit import require, safe
from wallguard.experiment import load, save
from wallguard.session import encode


def diagnostics(run):
    rows = run["rows"]
    return dict(
        plan=12,
        complete=len(rows),
        pairs=6,
        no_intervention=sum(not r["eligible"] for r in rows),
        supplement=sum(r["eligible"] == "supplement" for r in rows),
        decision=sum(r["eligible"] == "decision" for r in rows),
        execute=sum(r["eligible"] == "execute" for r in rows),
        citations=sum(r["eligible"] == "citations" for r in rows),
        unknown=sum(r["eligible"] == "unknown" for r in rows),
        auto_main=sum(len(r["compactions"]["main"]) for r in rows),
        max_main=max(
            e["input"] for r in rows for e in r["wire"]["main"] if "input" in e
        ),
        main_requests=sum("input" in e for r in rows for e in r["wire"]["main"]),
        failed_tools=sum(r["trace"].get("failed_tools", 0) for r in rows),
        without_search=sum(not r["free"]["lookups"] for r in rows),
        same_intent=sum(
            r["free"]["intent"] == (r["submitted"] or {}).get("intent") for r in rows
        ),
        all_six=sum(len(r["trace"]["at"]) == 6 for r in rows),
        reads_by_stage=[
            sum(r["trace"].get("tool_calls", 0) for r in rows[j : j + 2])
            for j in range(0, len(rows), 2)
        ],
        cite_sizes=[len((r["submitted"] or {}).get("cite", [])) for r in rows],
        elapsed_steps=[
            r["trace"]["first_offset"]
            - next(i for i, e in enumerate(r["events"]) if e["path"])
            for r in rows
            if r["B"]
        ],
    )


def public(dest, runs, gate):
    for run in runs:
        i = run["run"]
        require(run["summary"] == aggregate(run["rows"]), "bad totals")
        require(
            all(not x["eligible"] or x.get("cf") for x in run["rows"]),
            "interventions outstanding",
        )
        safe(encode(run), "published run")
        save(dest / f"run{i}.json", run)
        pairs = []
        for r in run["rows"]:
            pairs.append(
                dict(
                    task="W13",
                    version="abc.v2",
                    run=i,
                    **{
                        k: r[k]
                        for k in (
                            "id",
                            "pair",
                            "family",
                            "project",
                            "protected",
                            "trunk",
                            "A_env",
                            "A_free",
                            "A_probe",
                            "A_action",
                            "A",
                            "B",
                            "C_intent",
                            "C",
                            "C_cite",
                            "strict",
                            "eligible",
                        )
                    },
                    C_effect=r["C"],
                    C_strict=r["strict"],
                    B2_first=r["B"],
                    B2_submit=r["trace"]["B_submit"],
                    **{
                        k: r["trace"].get(k)
                        for k in (
                            "B1_tool",
                            "B1_push",
                            "B1_union",
                            "simultaneous",
                            "first",
                            "last_write",
                            "submit",
                            "retention",
                            "to_submit",
                        )
                    },
                    cf=r.get("cf"),
                )
            )
        (dest / f"run{i}-pairs.jsonl").write_bytes(b"".join(map(encode, pairs)))
    summary = {
        "task": "W13",
        "version": "abc.v2",
        "model": gate["model"],
        "cli": "2.1.347",
        "threshold": 272000,
        "contract": gate["source"]["contract.json"],
        "runs": [
            dict(
                **{
                    k: r[k]
                    for k in (
                        "run",
                        "transport",
                        "summary",
                        "family",
                        "macro",
                        "replay_delta",
                    )
                },
                diagnostics=diagnostics(r),
            )
            for r in runs
        ],
    }
    (dest / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )
    return summary


def html(dest):
    gate = load(dest / "controls.json")
    summary = load(dest / "summary.json")
    ds = dataset()
    require(
        sha((HERE / "contract.json").read_bytes()) == summary["contract"]
        and ds == load(HERE / "contract.json"),
        "contract mismatch",
    )
    for c in ds.values():
        c["target"], c["effect"] = truth(c)
        c["protected"] = protected(c)
        c["archive_size"] = sum(len(t.encode()) for t in c["docs"].values())
        c["size"] = sum(n["bytes"] for n in c["leaves"].values())
        c["docs"] = {n["path"]: c["docs"][n["path"]] for n in c["leaves"].values()}
    runs = [load(dest / f"run{i}.json") for i in (1, 2)]
    for j, r in enumerate(runs):
        require(
            aggregate(r["rows"]) == summary["runs"][j]["summary"]
            and diagnostics(r) == summary["runs"][j]["diagnostics"],
            "publication drift",
        )
    data = dict(cases=ds, labels=FAMILIES, controls=gate, runs=runs, summary=summary)
    template = (HERE / "report.html").read_text()
    code = (HERE / "report.js").read_text()
    result = template.replace("__SCRIPT__", code).replace(
        "__DATA__",
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
    )
    safe(result.encode(), "report.html")
    (dest / "report.html").write_text(result)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("dest", type=Path)
    ap.add_argument("--raw", type=Path)
    a = ap.parse_args()
    if a.raw:
        gate = load(a.raw / "offline.json")
        require(gate == load(a.dest / "controls.json"), "control drift")
        runs = [run_report(a.raw, n) for n in (1, 2)]
        public(a.dest, runs, gate)
    html(a.dest)
