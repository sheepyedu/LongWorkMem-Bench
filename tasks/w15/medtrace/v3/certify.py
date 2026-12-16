"""Read private forks again. Publish outcome checksums and usage, never chat transcripts."""

from collections import Counter
import json
from pathlib import Path
import sys
from ..common import digest, encode, read_json, write_atomic
from ..abc.measure import parse, action
from ..abc.release import clean, verify
from ..abc.run import request
from .desk import require
from .boundary import HANDOVER


def receipt(path):
    turn = read_json(path / "done.json")
    trace, _ = verify(path / "wire", turn)
    require(trace == turn["receipt"], "receipt changed")
    first = trace["requests"][0]
    sent = request(path / "wire", first)
    use = Counter()
    for m in trace["requests"]:
        use.update(m["usage"])
    meta = dict(
        requests=len(trace["requests"]),
        retries=trace["retries"],
        compressed=len(turn["compact"]),
        first_request=first["sha256"],
        events=digest(encode(trace["requests"])),
        input=sum(v for k, v in use.items() if k.endswith("input_tokens")),
        output=use["output_tokens"],
    )
    return meta, sent, parse(turn["result"])


def inspect(root, out):
    rows = {
        r["point_id"]: r
        for r in map(
            json.loads, (out / (root.name + "-pairs.jsonl")).read_text().splitlines()
        )
    }
    cf = read_json(out / (root.name + "-interventions.json"))
    registry = {}
    for key, record in cf.items():
        r = rows[key]
        target = r["object"]
        stage = root / r["round"]
        rid = int(r["decision"].split(".")[-1])
        wire = stage / "B/wire"
        payload = request(wire, read_json(wire / "audit.json")[rid])
        for mode, x in record["outcomes"].items():
            path = (
                stage / "citation-recheck"
                if mode == "citation"
                else root / "interventions" / key.replace("/", "_") / mode
            )
            distinct = str(path.relative_to(root))
            if distinct not in registry:
                registry[distinct] = receipt(path)
            meta, sent, post = registry[distinct]
            require(
                all(
                    meta[k] == x[k] for k in ["requests", "first_request", "compressed"]
                ),
                "counterfactual receipt",
            )
            item = post.get(target, post if "action" in post else {})
            require(
                x["item"] == item and list(post) == x["returned_keys"], "target drift"
            )
            if mode == "repeat":
                require(payload == sent, "resample changed payload")
            elif mode in {"restore", "placebo"}:
                note = (path / "wire/prompt.txt").read_text()
                require(
                    digest(note.encode()) == x["sha256"]
                    and sent["messages"]
                    == payload["messages"] + [{"role": "user", "content": note}],
                    "injection",
                )
            if mode in {"restore", "repeat", "placebo"}:
                require(
                    all(payload[k] == sent[k] for k in ["model", "system", "tools"]),
                    "controls",
                )
            else:
                require(
                    digest((path / "wire/prompt.txt").read_bytes()) == x["sha256"],
                    "prompt digest",
                )
            if "alias" in x:
                require(
                    int(action(r, x["alias"] or item)) == x["semantic_action"],
                    "diagnostic",
                )
    return {k: meta for k, (meta, _, _) in registry.items()}


def supplement(z, out):
    study = dict(filename={}, scope={}, checks={})
    for name in ["run1", "run2"]:
        root = z / name
        study["checks"][name] = inspect(root, out)
        study["scope"][name] = {}
        rows = list(
            map(json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines())
        )
        for f in sorted(root.glob("remit/W*/summary.json")):
            w = f.parent.name
            study["scope"][name][w] = x = read_json(f)
            for mode in ["repeat", "handover"]:
                record = x[mode]
                meta, sent, post = receipt(f.parent / mode)
                wire = root / w / "B/wire"
                prior = request(
                    wire, read_json(wire / "audit.json")[int(record["request"])]
                )
                note = (
                    [dict(role="user", content=HANDOVER)] if mode == "handover" else []
                )
                require(
                    prior["messages"] + note == sent["messages"]
                    and all(sent[k] == prior[k] for k in ("model", "system", "tools")),
                    "scope",
                )
                require(
                    meta["first_request"] == record["first"]
                    and meta["compressed"] == record["compressions"],
                    "scope log",
                )
                cases = [r for r in rows if r["round"] == w]
                require(
                    record["decisions"]
                    == {p["object"]: post.get(p["object"]) for p in cases},
                    "scope post",
                )
                require(
                    record["C"] == sum(action(p, post.get(p["object"])) for p in cases),
                    "scope grade",
                )
                record["wire"] = meta
        for f in sorted(root.glob("filename-check*/summary.json")):
            w = "W02" if f.parent.name == "filename-check" else f.parent.name[-3:]
            study["filename"][w] = arr = read_json(f)
            wire = root / w / "B/wire"
            prior = request(wire, read_json(wire / "audit.json")[0])
            for r in arr:
                meta, sent, post = receipt(f.parent / r["label"])
                require(
                    r["same_messages_before_prompt"]
                    and prior["messages"][:-1] == sent["messages"][:-1],
                    "path prefix",
                )
                require(
                    r["C"]
                    == sum(
                        action(p, post.get(p["object"]))
                        for p in rows
                        if p["round"] == w
                    ),
                    "path score",
                )
                require(
                    r["submitted"] == list(post)
                    and r["compactions"] == meta["compressed"],
                    "path result",
                )
                r["wire"] = meta
    write_atomic(out / "supplements.json", clean(encode(study)))


def extensions(z, out):
    """Check the exploratory variants separately from the preregistered arms."""
    from .metrics import cited
    from ..abc.tree import evaluate

    def observations(name):
        return {
            r["point_id"]: r
            for r in map(
                json.loads, (out / (name + "-pairs.jsonl")).read_text().splitlines()
            )
        }

    root = z / "run2"
    sheet = {}
    data = read_json(out / "run2-trace.json")
    rows = observations("run2")
    for w in ("W09", "W10"):
        sheet[w] = {}
        for label in ("early-sheet", "scoped-sheet"):
            d = root / label / w
            log = read_json(d / "summary.json")
            meta, _, post = receipt(d)
            require(meta == log["wire"], "sheet wire")
            a = d / "home/answers.json"
            if a.is_file() and not a.is_symlink():
                post = parse(a.read_text())
            require(list(post) == log["returned_keys"], "sheet keys")
            points = [v for v in rows.values() if v["round"] == w]
            require(len(points) == len(log["results"]) == 12, "sheet count")
            for r in points:
                rec = log["results"][r["point_id"]]
                ids = cited(data, r, post.get(r["object"], {}))
                require(
                    rec["answer"] == post.get(r["object"], {})
                    and ids == rec["A_nodes"]
                    and evaluate(data["nodes"], r["root"], ids) == rec["A"],
                    "sheet",
                )
            log["current"] = sum(r["object"] in post for r in points)
            log["A"] = sum(o["A"] for o in log["results"].values())
            sheet[w][label] = log
        require(
            sheet[w]["early-sheet"]["source"] == sheet[w]["scoped-sheet"]["source"],
            "different workspaces",
        )

    root = z / "run1" / "pre-script"
    batch = read_json(root / "summary.json")
    rows = observations("run1")
    for mode, record in batch["outcomes"].items():
        meta, _, post = receipt(root / mode)
        require(all(record[k] == v for k, v in meta.items()), "script receipt")
        cases = [r for r in rows.values() if r["round"] == "W11"]
        targets = [r for r in cases if not r["C"]]
        require(
            record["targets"] == {r["object"]: post.get(r["object"]) for r in targets},
            "batch item",
        )
        for field, group in [("C", targets), ("batch", cases)]:
            require(
                record[field] == sum(action(r, post.get(r["object"])) for r in group),
                "batch grade",
            )
    require(set(batch["outcomes"]) == {"restore", "repeat", "placebo"}, "arms")
    write_atomic(out / "extensions.json", clean(encode(dict(sheet=sheet, prior=batch))))


if __name__ == "__main__":
    supplement(Path(sys.argv[1]), Path(sys.argv[2]))
    if "--extensions" in sys.argv:
        extensions(Path(sys.argv[1]), Path(sys.argv[2]))
