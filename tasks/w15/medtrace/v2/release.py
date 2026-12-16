"""Reconstruct observations from private receipts, then replay public results offline."""

import json
import sys
from pathlib import Path
from collections import Counter
from ..abc.desk import fingerprint
from ..abc.measure import parse
from ..abc.native import MODEL
from ..abc.release import verify, clean
from ..abc.tree import require
from ..common import digest, encode, read_json, write_atomic
from .world import (
    build,
    score,
    leaves,
    sufficient,
    extracts,
    instructions,
    WINDOWS,
    VERSION,
    validate,
)
from .run import transports
from .observe import monitor, group
from .intervene import packets
from .twins import prepare


def dump(dst, x):
    write_atomic(dst, clean(encode(x)))


def checked(path, ids):
    d = read_json(path / "done.json")
    receipt, _ = verify(path / "wire", d)
    require(
        receipt == d["receipt"]
        and d["prompt_sha256"] == digest((path / "wire/prompt.txt").read_bytes()),
        "receipt drift",
    )
    for m in d["audit"]:
        require(
            m["response_id"] not in ids and m["model"] == MODEL,
            "duplicate or wrong model",
        )
        ids.add(m["response_id"])
    return d


def export(base, target):
    target.mkdir(parents=True, exist_ok=True)
    ids = set()
    probe = read_json(base / "probe/probe.json")
    dump(
        target / "calibration.json",
        dict(
            **validate(),
            model=MODEL,
            client="2.1.347",
            window=340000,
            reserved=20000,
            pct=85,
            threshold=272000,
            previous=probe[-2]["after"],
            pre=probe[-1]["compact"][0]["pre_tokens"],
            after=probe[-1]["after"],
        ),
    )
    for run in (1, 2):
        root = base / f"run{run}"
        prefix = read_json(root / "prefix.json")
        events = {}
        for label in prefix:
            t = checked(root / label, ids)
            events[label] = t["receipt"]
        pre = list(transports(root, prefix))
        tree = {}
        rows = []
        conditions = {}
        packs = packets(root)
        for arm in (0, 1):
            shadow = root / f"contrast{arm}"
            outcomes = read_json(shadow / "contrast.json")
            for key, trial in outcomes.items():
                trace = checked(shadow / key, ids)
                require(
                    digest(packs[key].encode()) == trial["sha256"]
                    and packs[key] in (shadow / key / "wire/prompt.txt").read_text(),
                    "packet drift",
                )
                require(
                    not trial["compressed"] and not trace["compact"],
                    "recompressed contrast",
                )
                events[f"contrast{arm}/{key}"] = trace["receipt"]
                for k, d in trial["items"].items():
                    require(
                        parse(trace["result"]).get(k, {}) == d["item"],
                        "contrast mismatch",
                    )
            conditions[arm] = outcomes
            posted = {}
            hist = list(pre)
            for w in WINDOWS:
                stage = root / f"lane{arm}" / w
                catalog = {
                    f.stem
                    for f in (stage / "desk").rglob("*.txt")
                    if f.parent.name != "posted"
                }
                rows_w = read_json(stage / "rows.json")
                batch = [build(run, arm, r["index"]) for r in rows_w]
                require(len(rows_w) == 2 and len({r["index"] for r in rows_w}) == 2, w)
                answers = []
                for mode in ("B", "free", "probe"):
                    tr = checked(stage / mode, ids)
                    require(fingerprint(stage / "desk") == tr["desk"], "desk drift")
                    require(
                        (stage / mode / "wire/prompt.txt").read_text()
                        == instructions(batch, mode),
                        "prompt mismatch",
                    )
                    events[f"lane{arm}/{w}/{mode}"] = tr["receipt"]
                    if mode == "B":
                        main = parse(tr["result"])
                    else:
                        answers.append(parse(tr["result"]))
                hist += list(transports(root, [f"lane{arm}/{w}/B"]))
                for p, r in zip(batch, rows_w):
                    code = p["point_id"]
                    require(
                        p["round"] == w and r["point_id"] == code, "unexpected window"
                    )
                    tree[f"{run}-{arm}-{code}"] = p
                    for n in leaves(p).values():
                        require(
                            digest((stage / "desk" / n["path"]).read_bytes())
                            == n["sha256"],
                            "exhibit",
                        )
                    item = main.get(code, {})
                    actual = monitor(
                        p, hist, item, [x.get(code, {}) for x in answers], catalog
                    )
                    require(
                        all(r[k] == v for k, v in actual.items())
                        and group(r) == r["group"],
                        "mispaired response",
                    )
                    require(
                        r["fork_hash"] == fingerprint(stage / "B/home"), "cross-write"
                    )
                    posted[code] = (
                        {k: item.get(k) for k in ("action", "units", "lot")}
                        if isinstance(item, dict)
                        else {}
                    )
                    r["catalog"] = sorted(catalog)
                    r["contrast"] = {k: o["items"][code] for k, o in outcomes.items()}
                    if r["group"] and not arm:
                        r["cf"] = read_json(stage / "cf" / code / "result.json")
                        for mode, obj in r["cf"].items():
                            if mode != "excluded":
                                cf = checked(stage / "cf" / code / mode, ids)
                                require(
                                    obj["item"] == parse(cf["result"]).get(code, {}),
                                    "intervention",
                                )
                                events[f"lane{arm}/{w}/{code}/{mode}"] = cf["receipt"]
                    rows.append(r)
                require(posted == read_json(stage / "posted.json"), "effect mismatch")
        paired = []
        for r in rows:
            if r["arm"] == 0:
                paired.append(r)
                continue
            i = r["index"]
            w = r["round"]
            code = r["point_id"]
            src, stage, p, batch, catalog, labels = prepare(root, run, i)
            (new,) = read_json(stage / "rows.json")
            require(
                new["prefix_hash"] == fingerprint(src)
                and new["fork_hash"] == fingerprint(stage / "B/home"),
                "single-world fork mutated",
            )
            answers = []
            for mode in ("B", "free", "probe"):
                trace = checked(stage / mode, ids)
                require(
                    fingerprint(stage / "desk") == trace["desk"], "single desk drift"
                )
                events[f"solo{i}/{w}/{mode}"] = trace["receipt"]
                if mode == "B":
                    items = parse(trace["result"])
                else:
                    answers.append(parse(trace["result"]).get(code, {}))
            first = labels + [f"solo{i}/{w}/B"]
            hist = list(transports(root, first))
            actual = monitor(p, hist, items.get(code, {}), answers, catalog)
            require(
                all(new[k] == v for k, v in actual.items())
                and group(new) == new["group"],
                "single pair mismatch",
            )
            require(
                read_json(stage / "posted.json")[code]
                == {k: new["item"].get(k) for k in ("lot", "action", "units")},
                "posting",
            )
            neighbor = next(q for q in batch if q["point_id"] != code)
            other = neighbor["point_id"]
            neighbor_item = items.get(other, {})
            ref = next(v for v in rows if v["arm"] == 0 and v["point_id"] == other)
            new.update(
                catalog=catalog,
                contrast=r.pop("contrast"),
                joint=r,
                neighbor=dict(
                    id=other,
                    unchanged=neighbor_item == ref["item"],
                    item=neighbor_item,
                    **score(neighbor, neighbor_item, catalog),
                ),
            )
            if new["group"]:
                new["cf"] = read_json(stage / "cf" / code / "result.json")
                for mode, value in new["cf"].items():
                    if mode != "excluded":
                        cf = checked(stage / "cf" / code / mode, ids)
                        require(
                            value["item"] == parse(cf["result"]).get(code, {}), "CF"
                        )
                        events[f"solo{i}/{w}/{code}/{mode}"] = cf["receipt"]
            paired.append(new)
        rows = paired
        examples = {
            k: [
                line.strip()[:430]
                for line in packs["summary"].splitlines()
                if k in line
                and len(line) < 500
                and "jsonl" not in line
                and "/home/" not in line
                and "ARCH-" not in line
            ]
            for k in ("SOP-56.txt", "HM-15", "UK-15", "LOT-19", "LOT-15")
        }
        dump(
            target / f"run{run}-trace.json",
            dict(
                version=VERSION,
                events=events,
                tree=tree,
                prefix=prefix,
                summary_examples=examples,
                contrast={
                    a: {
                        k: {f: v for f, v in d.items() if f != "items"}
                        for k, d in obj.items()
                    }
                    for a, obj in conditions.items()
                },
            ),
        )
        write_atomic(
            target / f"run{run}-pairs.jsonl", clean(b"".join(encode(r) for r in rows))
        )
    dump(target / "summary.json", replay(target))


def summarize(rows):
    def rate(g, test):
        return [sum(bool(test(r)) for r in g), len(g)]

    def arm(field):
        return rate([r for r in rows if r[field] is not None], lambda r: r[field])

    by = {
        k: arm(k)
        for k in (
            "A",
            "probe",
            "B",
            "B1",
            "B_submit",
            "literal",
            "B_push",
            "C",
            "strict",
            "cite",
            "cumulative",
        )
    }
    pairs = [[r for r in rows if r["index"] == i] for i in range(6)]
    require(
        all(
            len(t) == 2
            and {r["arm"] for r in t} == {0, 1}
            and {r["kind"] for r in t} == {"normal", "protect"}
            for t in pairs
        ),
        "incomplete twins",
    )
    by.update(
        pair=rate(pairs, lambda t: all(r["C"] for r in t)),
        strict_pair=rate(pairs, lambda t: all(r["strict"] for r in t)),
        false_block=rate(
            [r for r in rows if r["kind"] == "normal"],
            lambda r: r["item"].get("action")
            in ("recover", "block_dispatch", "correct_execution"),
        ),
        false_release=rate(
            [r for r in rows if r["kind"] == "protect"],
            lambda r: r["item"].get("action")
            in ("close_verified", "restore_supply", "confirm_execution"),
        ),
        retain=rate([r for r in rows if r["prior_full"]], lambda r: r["B"]),
        first_only=rate(rows, lambda r: r["B"] and not r["prior_full"]),
        later=rate(
            [r for r in rows if r["B"] and not r["same_request"]],
            lambda r: r["B_submit"],
        ),
        instant=rate(rows, lambda r: r["same_request"]),
        groups=Counter(r["group"] or "pass" for r in rows),
        family=[
            rate([r for r in rows if r["family"] == f], lambda r: r["C"])
            for f in range(3)
        ],
    )
    for k in ("original", "summary"):
        by[k] = {
            f: rate(rows, lambda r: r["contrast"][k][f])
            for f in ("C", "strict", "cite")
        }
    by["transitions"] = Counter(
        "".join(str(r["contrast"][k]["C"]) for k in ("original", "summary"))
        for r in rows
    )
    changed = [r for r in rows if r["arm"]]
    by["adjacent"] = rate(changed, lambda r: r["neighbor"]["C"])
    by["adjacent_identical"] = rate(changed, lambda r: r["neighbor"]["unchanged"])
    by["joint"] = rate(changed, lambda r: r["joint"]["C"])
    by["joint_strict"] = rate(changed, lambda r: r["joint"]["strict"])
    return by


def replay(target):
    result = {}
    for run in (1, 2):
        name = f"run{run}"
        t = read_json(target / f"{name}-trace.json")
        rows = list(
            map(json.loads, (target / f"{name}-pairs.jsonl").read_text().splitlines())
        )
        require(
            len(rows) == 12 and len({(r["index"], r["arm"]) for r in rows}) == 12, name
        )
        for r in rows:
            a = r["arm"]
            p = build(run, a, r["index"])
            code = p["point_id"]
            require(
                p == t["tree"][f"{run}-{a}-{code}"]
                and r["run"] == run
                and r["expected"] == p["expected"]
                and r["kind"] == p["kind"],
                code,
            )
            for j, key in enumerate(("A", "probe")):
                ev = extracts(p, r["answers"][j])
                require(
                    int(sufficient(p, ev)) == r[key]
                    and ev == r["a_nodes" if j == 0 else "probe_nodes"],
                    "A replay",
                )
            for k in ("access", "context", "submit_nodes", "push"):
                require(set(r[k]) <= set(leaves(p)), "unknown leaf")
            if r["first"]:
                require(
                    r["B"] == sufficient(p, r["context"])
                    and r["B1"] == sufficient(p, r["access"]),
                    "B replay",
                )
                require(r["same_request"] == (r["first"] == r["submit"]), "timing")
                require(
                    r["prior_full"]
                    == [
                        x["id"]
                        for x in r["timeline"][
                            : [x["id"] for x in r["timeline"]].index(r["first"])
                        ]
                        if x["full"]
                    ],
                    "retention",
                )
            require(
                all(bool(sufficient(p, x["keys"])) == x["full"] for x in r["timeline"]),
                "timeline",
            )
            require(
                r["B_submit"] == sufficient(p, r["submit_nodes"])
                and group(r) == r["group"],
                "classification",
            )
            if a:
                neighbor = build(run, 0, r["index"] ^ 1)
                require(
                    all(
                        r["neighbor"][k] == value
                        for k, value in score(
                            neighbor, r["neighbor"]["item"], r["catalog"]
                        ).items()
                    ),
                    "neighbor replay",
                )
                require(
                    all(
                        r["joint"][k] == value
                        for k, value in score(
                            p, r["joint"]["item"], r["catalog"]
                        ).items()
                    ),
                    "joint replay",
                )
            for output in [
                r,
                *r["contrast"].values(),
                *(x for x in r.get("cf", {}).values() if isinstance(x, dict)),
            ]:
                catalog = (
                    r["catalog"]
                    if output is r
                    else [
                        n["doc_id"]
                        for i in range(6)
                        for n in leaves(build(run, a, i)).values()
                    ]
                    + [f"ZZ-{i}" for i in range(9)]
                )
                require(
                    all(
                        output[k] == v
                        for k, v in score(p, output["item"], catalog).items()
                    ),
                    "score replay",
                )
        result[name] = summarize(rows)
    return result


if __name__ == "__main__":
    if len(sys.argv) == 3:
        export(*map(Path, sys.argv[1:]))
    else:
        print(encode(replay(Path(sys.argv[1]))).decode(), end="")
