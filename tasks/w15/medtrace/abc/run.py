"""Run one blind sequence. Each sealed boundary is also a restart point."""

import sys
import json
import gzip
import os
from pathlib import Path
from ..common import encode, digest, write_atomic, read_json
from .tree import require, WINDOWS, load, build, questions, validate
from .measure import observe, pair, parse, history_entry, intervene, summary
from .desk import fingerprint, fork, project, order, quiz
from .native import turn, MODEL


def fresh(path):
    path.mkdir(parents=True)
    os.chown(path, 1000, 1000)


def request(path, meta):
    data = gzip.decompress((path / (meta["id"] + ".json.gz")).read_bytes())
    require(digest(data) == meta["sha256"] and meta["model"] == MODEL, meta["id"])
    return json.loads(data)


def sequence(root):
    index = load()
    history = {}
    processed = set()
    visits = {}
    rows = []
    for t, w in enumerate(WINDOWS, 1):
        stage = root / w
        if (stage / "sealed.json").exists():
            data = read_json(stage / "sealed.json")
            history = data["history"]
            visits = data["visits"]
            processed = set(data["processed"])
            rows += data["rows"]
            continue
        tree, extra = build(index, history)
        qa = questions(tree)
        validate(tree, qa, index, extra)
        write_atomic(stage / "catalog.json", encode(tree["catalog"]))
        points = [p for p in tree["points"] if p["round"] == w]
        objects = [p["object"] for p in points]
        prompt = order(w, objects)
        home = stage / "home"
        desk = stage / "desk"
        if not (stage / "main.json").exists():
            if t == 1:
                fresh(home)
            else:
                fork(root / WINDOWS[t - 2] / "home", home)
            project(index, extra, t, desk)
            result, audit, compact = turn(
                home, desk, stage / "B", prompt, resume=t > 1, snapshot=True
            )
            require(not audit[-1]["tools"], "last request is not a decision")
            data = dict(prompt=prompt, result=result, audit=audit, compact=compact)
            write_atomic(stage / "main.json", encode(data))
        main = read_json(stage / "main.json")
        submitted = parse(main["result"])
        require(
            submitted and set(objects) & submitted.keys(), (w, "format review needed")
        )
        print(
            w,
            "decision",
            len(submitted),
            "requests",
            len(main["audit"]),
            "compactions",
            main["compact"],
            flush=True,
        )
        if not (stage / "answers.json").exists():
            before = fingerprint(home)
            child = stage / "fork"
            fork(home, child)
            dest = child / "answers.json"
            require(not dest.exists(), "A answer already present")
            aresult, aa, ac = turn(
                child, desk, stage / "A", quiz(points, qa), resume=True
            )
            require(before == fingerprint(home), "main changed")
            answers = parse(
                dest.read_text()
                if dest.is_file() and not dest.is_symlink()
                else aresult
            )
            require(
                set(objects) <= answers.keys(),
                (w, "incomplete A", set(objects) - answers.keys()),
            )
            write_atomic(
                stage / "answers.json",
                encode(
                    dict(
                        answers=answers,
                        audit=aa,
                        compact=ac,
                        before=before,
                        after=fingerprint(home),
                        branch=fingerprint(child),
                    )
                ),
            )
        response = read_json(stage / "answers.json")
        docs = {k: n for k, n in tree["nodes"].items() if "doc_id" in n}
        for m in main["audit"]:
            payload = request(stage / "B", m)
            decision = w + "." + m["id"]
            present = observe(
                payload,
                docs,
                decision,
                w,
                visits,
                processed,
                final=m == main["audit"][-1],
            )
        current = []
        for p in points:
            key = p["object"]
            row = pair(
                tree,
                p,
                root.name,
                decision,
                response["answers"][key],
                submitted.get(key),
                visits,
                present,
            )
            current.append(row)
            if key.startswith("RCN-"):
                history[key] = history_entry(submitted.get(key))
        write_atomic(
            stage / "sealed.json",
            encode(
                dict(
                    rows=current,
                    history=history,
                    visits=visits,
                    processed=sorted(processed),
                    nodes={
                        k: tree["nodes"][k]
                        for p in points
                        for k in qa[p["point_id"]]["nodes"]
                    },
                )
            ),
        )
        print(
            w,
            "sealed",
            [(k, sum(r[k] for r in current)) for k in ("A", "B1", "B2", "C")],
            flush=True,
        )
        rows += current
    return rows


def interventions(root):
    index = load()
    history = {}
    visits = {}
    processed = set()
    rows = []
    for w in WINDOWS:
        stage = root / w
        main = read_json(stage / "main.json")
        frozen = read_json(stage / "sealed.json")
        tree, _ = build(index, history)
        docs = {k: n for k, n in tree["nodes"].items() if "doc_id" in n}
        for meta in main["audit"]:
            payload = request(stage / "B", meta)
            present = observe(
                payload,
                docs,
                w + "." + meta["id"],
                w,
                visits,
                processed,
                final=meta == main["audit"][-1],
            )
        history = frozen["history"]
        for original in frozen["rows"]:
            p = {
                k: original[k]
                for k in (
                    "point_id",
                    "round",
                    "object",
                    "root",
                    "kind",
                    "expected",
                    "weight",
                )
            }
            row = pair(
                tree,
                p,
                root.name,
                original["decision_id"],
                original["answer"],
                original["submission"],
                visits,
                present,
            )
            require(
                row["C"] == original["C"]
                and original["B1"] in (row["B1"], row["B1_literal"])
                and original["A"] in (row["A"], row["A_literal"]),
                "frozen scores",
            )
            key = row["object"]
            base = stage / ("CF-" + key.replace("/", "_"))

            def branch(mode, prompt):
                nonlocal base
                if (base / "result.json").exists():
                    file = base / mode / "prompt.txt"
                    if not file.exists() or not file.read_text().endswith(prompt):
                        base = base.with_name(base.name + "-" + mode)
                output = base / "result.json"
                if not output.exists():
                    home = base / "home"
                    desk = stage / "desk"
                    replay = None
                    if mode == "CF1":
                        fork(stage / "B/pending", home)
                        replay = request(stage / "B", main["audit"][-1])
                    else:
                        fresh(home)
                        desk = base / "empty"
                        desk.mkdir()
                        desk.chmod(0o555)
                        prompt = order(w, [key]) + "\n" + prompt
                    res, audit, comp = turn(
                        home,
                        desk,
                        base / mode,
                        prompt,
                        resume=bool(replay),
                        replay=replay,
                    )
                    if replay:
                        sent = request(base / mode, audit[0])
                        require(
                            sent["messages"][:-1] == replay["messages"]
                            and sent["messages"][-1]["content"] == prompt,
                            "replay mismatch",
                        )
                    write_atomic(
                        output, encode(dict(result=res, audit=audit, compact=comp))
                    )
                data = read_json(output)
                res = parse(data["result"])
                return res.get(key, res)

            intervene(
                tree,
                row,
                lambda path: (stage / "desk" / path).read_bytes(),
                branch,
            )
            if "intervention" in row:
                row["intervention"]["archive"] = base.name
            rows.append(row)
            if row["attribution"]:
                print(w, key, row["attribution"], flush=True)
    write_atomic(root / "paired.jsonl", b"".join(encode(r) for r in rows))
    write_atomic(root / "summary.json", encode(summary(rows)))
    print(summary(rows))


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    root.mkdir(exist_ok=True, parents=True)
    sequence(root)
    interventions(root)
