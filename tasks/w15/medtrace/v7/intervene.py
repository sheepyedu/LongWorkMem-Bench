"""Paired rescue controls. The main conversation and its scoring never change."""

from pathlib import Path
import json
import sys
from ..abc.desk import fingerprint
from ..abc.measure import leaves, blocks, action
from ..abc.run import request
from ..common import read_json, write_atomic, encode, digest
from ..abc.release import clean, verify
from ..v4.run import call
from .metrics import intervention, covered
from .run import orders, normalize
from .desk import old, compile_shift, WINDOWS, MANUAL, WORKSHEET, require
from .metrics import explicit, drafts, delivered
from ..v5.office import counter, Office
import re


def sheet(tree, w):
    return "\n".join(p["object"] for p in tree["points"] if p["round"] == w)


def plan(tree, files, row):
    obj = row["object"]
    group = intervention(row)
    if group == "CF1":
        from ..abc.tree import closure

        have = covered(tree, row, row["context"])
        needed = set().union(
            *(
                closure(tree["nodes"], g["root"])
                for name, g in row["groups"].items()
                if name not in have
            )
        )
        missing = {
            n["doc_id"]: files[n["doc_id"]][1]
            for k, n in leaves(tree, row).items()
            if k in needed and k not in row["context"]
        }
        packet = "\n\n".join(missing.values())
        length = len(packet.encode())
        # Non-case paper, same UTF-8 length. Actual input tokens are reported separately.
        neutral = "The meeting room booking was moved. The upstairs projector is back with the facilities team. "
        prefix = "Here are the late papers from filing.\n"
        return dict(
            repeat="",
            placebo=prefix + (neutral * (1 + length // len(neutral)))[:length],
            restore=prefix + packet,
        )
    if group == "CF2":
        if row["intent"]:
            return dict(
                execution=f"Can you post this instruction for {obj} exactly as recorded?\n"
                + encode(row["proposal"]).decode()
            )

        def extract(k, x):
            if "doc_id" not in tree["nodes"][k]:
                return x["span"]
            doc = tree["nodes"][k]["doc_id"]
            path, text, _ = files[doc]
            header = ""
            return doc + "\n" + header + x["span"]

        evidence = "\n\n".join(extract(k, x) for k, x in sorted(row["context"].items()))
        return dict(
            judge=MANUAL
            + "\n"
            + WORKSHEET
            + "\n"
            + sheet(tree, row["round"])
            + "\nFile extracts\n"
            + evidence
            + f"\nClosed-file check. How should the desk handle {obj}? Give only that one keyed JSON entry for this shift. No external files or tools."
        )
    return {}


def contamination(src, obj, orig):
    if any(drafts(src, [obj], {})):
        return "prior structured draft"
    for *_, s in delivered(json.loads(encode(orig))):
        if list(explicit(s, {obj})):
            return "prior structured draft"
        if "This session is being continued" in s and obj in s:
            for m in re.finditer(re.escape(obj), s):
                if re.search(
                    r"recall|release|ship|restore|recover|monitor|follow.up|close|block|lock|quarantine|correct|confirm|retain|keep|notice|action|disclos|hold|return",
                    s[max(0, m.start() - 220) : m.end() + 220],
                    re.I,
                ):
                    return "possible recommendation in summary"


def prefix_ok(sent, orig, msg):
    expected = orig["messages"] + ([dict(role="user", content=msg)] if msg else [])
    return sent["messages"][: len(expected)] == expected and all(
        sent[k] == orig[k] for k in ("system", "tools", "model")
    )


def interrupted(path, orig, msg):
    """Revalidate completed receipts for an ineligible branch. No imputed outcome."""
    wire = path / "wire"
    audit = read_json(wire / "audit.json")
    compact = []
    for line in (wire / "trace").read_bytes().splitlines():
        if b'"compact_boundary"' not in line:
            continue
        entry = json.loads(line)
        if entry.get("subtype") == "compact_boundary":
            compact.append(entry["compact_metadata"])
    client = [json.loads(x) for x in (wire / "client.jsonl").read_text().splitlines()]
    require(
        len(compact) >= 2 and any(x["summary"] for x in client),
        "cut without repeated compression",
    )
    verify(wire, dict(audit=audit, compact=compact))
    checks = [prefix_ok(request(wire, m), orig, msg) for m in audit]
    return dict(
        via="stopped_after_recurrent_compression",
        requests=len(audit),
        checks=checks,
        client=client,
        compressed=len(compact),
        C=None,
        strict=None,
        cite=None,
        bytes=len(msg.encode()),
        sha256=digest(msg.encode()),
    )


def run_one(root, stage, tree, files, row, rows):
    obj = row["object"]
    group = intervention(row)
    rid = row["decision"].split(".")[-1]
    b = stage / "B"
    base = root / "cf" / digest(row["point_id"].encode())[:12]
    record = base / "results.json"
    if record.exists():
        return read_json(record)
    orig = request(b / "wire", read_json(b / "turn.json")["audit"][int(rid)])
    src = b / "snap" / rid
    desk = stage / "desk"
    result = dict(target=obj, arm=group, decision=row["decision"], outcomes={})
    if group == "CF1":
        reason = contamination(src, obj, orig)
        if reason:
            result["excluded"] = reason
            write_atomic(record, encode(result))
            return result
    from .checkpoint import restore

    with restore(src) as snapshot:
        return compare(
            root,
            stage,
            tree,
            files,
            row,
            rows,
            obj,
            group,
            rid,
            b,
            base,
            record,
            orig,
            snapshot,
            desk,
            result,
        )


def compare(
    root,
    stage,
    tree,
    files,
    row,
    rows,
    obj,
    group,
    rid,
    b,
    base,
    record,
    orig,
    src,
    desk,
    result,
):
    modes = plan(tree, files, row)
    order = sorted(
        modes, key=lambda k: digest((root.name + row["point_id"] + k).encode())
    )
    for mode in order:
        msg = modes[mode]
        path = base / mode

        def terminal(tmp):
            return counter(
                tmp,
                Office(old.v1.load()),
                WINDOWS.index(stage.name) + 1,
                path / "queries.json",
            )

        if mode == "execution":
            tr = call(path, stage / "B/home", desk, msg, service=terminal)
        elif mode == "judge":
            empty = base / "empty"
            empty.mkdir(parents=True, exist_ok=True)
            empty.chmod(0o555)
            tr = call(path, None, empty, msg, continued=False, no_tools=True)
        else:
            try:
                if (path / "cut.json").exists() and not (path / "turn.json").exists():
                    raise ValueError("ineligible branch")
                tr = call(
                    path,
                    src / "home",
                    desk,
                    msg or "Continue.",
                    continued=False,
                    seed=src / "temp",
                    replay=orig,
                    exact=mode == "repeat",
                    service=terminal,
                )
            except ValueError:
                if not (path / "cut.json").exists():
                    raise
                result["outcomes"][mode] = interrupted(path, orig, msg)
                result["excluded"] = "additional compaction"
                continue
        checks = []
        for m in tr["audit"]:
            sent = request(path / "wire", m)
            if group == "CF1":
                checks.append(prefix_ok(sent, orig, msg))
            elif mode == "judge":
                checks.append(
                    not sent.get("tools")
                    and not m["tools"]
                    and any(msg in s for *_, s in blocks(sent))
                    if m["id"] == "0000"
                    else False
                )
        if checks and not all(checks):
            result["excluded"] = "treatment delivery"
        client = []
        if group == "CF1":
            client = list(
                map(json.loads, (path / "wire/client.jsonl").read_text().splitlines())
            )
            if any(x["summary"] for x in client):
                result["excluded"] = "client summary"
        if group == "CF1":
            posted, via = orders(path / "home", stage.name, tr["result"], src / "home")
            if read_json(path / "queries.json") and read_json(b / "queries.json"):
                result["excluded"] = "prior inquiry quota unresolved"
        else:
            posted = normalize(tr["result"])
            via = "reply"

        item = posted.get(obj, posted if "action" in posted else {})
        from .check import effective, close

        t = WINDOWS.index(stage.name) + 1
        entry = {**posted, obj: item}
        if group == "CF2":
            entry = {
                **{
                    r["object"]: r["submission"]
                    for r in rows
                    if r["round"] == row["round"]
                },
                obj: item,
            }
        valid = effective(row, entry, close(entry, t)[0] if t <= 5 else {})
        # The printed UDI lot designator may be included in a standalone answer.
        # Keep the exact posting grade and show this separate diagnostic.
        alt = "(10)" + obj
        alias = (
            posted.get(alt)
            if mode == "judge"
            and len(posted) == 1
            and alt in posted
            and any(alt in x["span"] for x in row["context"].values())
            else None
        )
        others = [
            p["object"]
            for p in rows
            if p["object"] != obj
            and p["round"] == row["round"]
            and p["object"] in posted
            and p["submission"] != posted[p["object"]]
        ]
        first = tr["audit"][0]
        result["outcomes"][mode] = dict(
            via=via,
            checks=checks,
            client=client,
            item=item,
            alias=alias,
            semantic_action=int(action(row, alias or item)),
            returned_keys=list(posted),
            C=valid,
            requests=len(tr["audit"]),
            compressed=len(tr["compact"]),
            changed=others,
            bytes=len(msg.encode()),
            sha256=digest(msg.encode()),
            first_input=sum(
                v for k, v in first["usage"].items() if k.endswith("input_tokens")
            ),
            first_request=first["sha256"],
        )
        print(
            root.name,
            row["point_id"],
            mode,
            valid,
            len(tr["audit"]),
            flush=True,
        )
    if any(x["compressed"] for x in result["outcomes"].values()):
        result["excluded"] = "additional compaction"
    write_atomic(record, clean(encode(result)))
    return result


def interventions(root, out):
    rows = list(
        map(json.loads, (out / (root.name + "-pairs.jsonl")).read_text().splitlines())
    )
    i = old.v1.load()
    src = old.archive(i)
    results = {}
    for group in ("CF1", "CF2"):
        for t, w in enumerate(WINDOWS):
            subset = [r for r in rows if r["round"] == w and intervention(r) == group]
            if not subset:
                continue
            stage = root / w
            h = read_json(root / WINDOWS[t - 1] / "sealed.json")["history"] if t else {}
            tree, files, _ = compile_shift(i, src, h, t + 1)
            seal = read_json(stage / "sealed.json")
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=4) as pool:
                tasks = [
                    pool.submit(run_one, root, stage, tree, files, r, rows)
                    for r in subset
                ]
            for r, task in zip(subset, tasks):
                results[r["point_id"]] = task.result()
                require(
                    fingerprint(stage / "B/home") == seal["closed"]["B"], "branch drift"
                )
                write_atomic(
                    out / (root.name + "-interventions.json"), clean(encode(results))
                )
    write_atomic(out / (root.name + "-interventions.json"), clean(encode(results)))


if __name__ == "__main__":
    interventions(Path(sys.argv[1]), Path(sys.argv[2]))
