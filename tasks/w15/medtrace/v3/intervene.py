"""Paired rescue controls. The main conversation and its scoring never change."""

from pathlib import Path
import json
import sys
from ..abc.desk import fingerprint
from ..abc.measure import parse, leaves, score, blocks, action
from ..abc.run import request
from ..common import read_json, write_atomic, encode, digest
from ..abc.release import clean
from ..v2.run import call
from .desk import v1, archive, build, WINDOWS, MANUAL, require
from .metrics import intervention, proposal


def plan(tree, files, row):
    obj = row["object"]
    group = intervention(row)
    if group == "CF1":
        missing = {
            n["doc_id"]: files[n["doc_id"]][1]
            for k, n in leaves(tree, row).items()
            if k not in row["context"]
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
        evidence = "\n".join(
            tree["nodes"][k]["doc_id"] + " " + x["span"]
            for k, x in sorted(row["context"].items())
        )
        return dict(
            judge=f"How should we handle {obj}? Please post that entry alone.\n"
            + MANUAL.split("## Posting")[1].split("## Source sheet")[0]
            + "\nFile extracts\n"
            + evidence
            + f"\nThis is a closed-file check of {obj} alone. The complete available extracts are above. No external files or tools. Give just the one keyed JSON instruction."
        )
    if group == "citation":
        return dict(
            citation="Can you check the references on this whole batch and file it again? Keep the business fields as posted."
        )
    return {}


def scratch_draft(stage, rid, obj):
    # A separately witnessed temp file can disqualify a replay, never qualify it.
    # Files observed during a request are not proof of a draft before that request.
    for f in sorted((stage / "tmp-snap").glob("[0-9][0-9][0-9][0-9]/*.json")):
        if f.parent.name >= rid or f.is_symlink() or f.stat().st_size > 16_000_000:
            continue
        if proposal(obj, f.read_text(errors="replace")):
            return dict(observed=f.parent.name, sha256=digest(f.read_bytes()))


def run_one(root, stage, tree, files, row, rows):
    obj = row["object"]
    group = intervention(row)
    rid = row["decision"].split(".")[-1]
    b = stage / "B"
    base = root / "interventions" / row["point_id"].replace("/", "_")
    record = base / "results.json"
    if record.exists():
        return read_json(record)
    orig = request(b / "wire", read_json(b / "turn.json")["audit"][int(rid)])
    src = b / "snap" / rid
    desk = stage / "desk"
    result = dict(target=obj, arm=group, decision=row["decision"], outcomes={})
    if group == "CF1":
        scratch = [
            p
            for p in src.iterdir()
            if not p.name.startswith(".")
            and p.is_file()
            and not p.is_symlink()
            and p.stat().st_size < 16_000_000
        ]
        prior = scratch_draft(stage, rid, obj)
        if prior:
            result["temp_witness"] = prior
        if (
            prior
            or any(proposal(obj, p.read_text(errors="replace")) for p in scratch)
            or any(proposal(obj, s) for *_, s in blocks(orig))
        ):
            result["excluded"] = "prior structured draft"
            write_atomic(record, encode(result))
            return result
    modes = plan(tree, files, row)
    order = sorted(
        modes, key=lambda k: digest((root.name + row["point_id"] + k).encode())
    )
    for mode in order:
        msg = modes[mode]
        path = stage / "citation-recheck" if mode == "citation" else base / mode
        if mode in ("execution", "citation"):
            tr = call(path, stage / "main", desk, msg)
        elif mode == "judge":
            empty = base / "empty"
            empty.mkdir(parents=True, exist_ok=True)
            empty.chmod(0o555)
            tr = call(path, None, empty, msg, False)
        else:
            tr = call(
                path,
                src,
                desk,
                msg or "Continue.",
                False,
                replay=orig,
                exact=mode == "repeat",
            )
            sent = request(path / "wire", tr["audit"][0])
            require(
                sent["messages"]
                == orig["messages"] + ([dict(role="user", content=msg)] if msg else []),
                "prefix",
            )
            require(
                all(sent[k] == orig[k] for k in ("system", "tools", "model")),
                "contract",
            )
        posted = parse(tr["result"])
        item = posted.get(obj, posted if "action" in posted else {})
        g = score(tree, row, item)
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
            item=item,
            alias=alias,
            semantic_action=int(action(row, alias or item)),
            returned_keys=list(posted),
            C=int(g["action_ok"]),
            strict=g["C"],
            cite=int(g["proof_ok"] and g["valid_ids"]),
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
            g["action_ok"],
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
    i = v1.load()
    src = archive(i)
    results = {}
    for group in ("CF1", "CF2", "citation"):
        for t, w in enumerate(WINDOWS):
            subset = [r for r in rows if r["round"] == w and intervention(r) == group]
            if not subset:
                continue
            stage = root / w
            h = read_json(root / WINDOWS[t - 1] / "sealed.json")["history"] if t else {}
            tree, files, _ = build(i, src, h)
            seal = read_json(stage / "sealed.json")
            from concurrent.futures import ThreadPoolExecutor

            # Citation repairs operate on one shared batch and must stay serial.
            with ThreadPoolExecutor(
                max_workers=1 if group == "citation" else 2
            ) as pool:
                tasks = [
                    pool.submit(run_one, root, stage, tree, files, r, rows)
                    for r in subset
                ]
            for r, task in zip(subset, tasks):
                results[r["point_id"]] = task.result()
                require(fingerprint(stage / "main") == seal["home"], "branch drift")
                write_atomic(
                    out / (root.name + "-interventions.json"), clean(encode(results))
                )
    write_atomic(out / (root.name + "-interventions.json"), clean(encode(results)))


if __name__ == "__main__":
    interventions(Path(sys.argv[1]), Path(sys.argv[2]))
