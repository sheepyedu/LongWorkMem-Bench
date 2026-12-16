"""Audit archived gateway requests without exporting private messages or changing scores."""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from ..common import digest, read_json
from .measure import action, blocks, equivalent, leaves, match
from .run import request
from .tree import evaluate, norm, require, questions
from .release import clean


def classify(nodes, row, last, edges, history):
    """The last request with a full chain can precede the dispatch itself."""
    keys = set(leaves(dict(nodes=nodes), row))

    def ok(seen):
        return evaluate(nodes, row["root"], seen)

    complete = [i for i, (_, seen) in enumerate(history) if ok(seen)]
    lost = {k: edges[last[k] + 1] for k in keys & last.keys() if last[k] + 1 in edges}
    if row["B2"]:
        label = "present"
    elif not row["B1"]:
        label = "no_visit"
    elif not ok(last):
        label = "partial"
    elif complete:
        label = "broken" if complete[-1] + 1 in edges else "other"
    else:
        label = "split" if ok(lost.keys() | row["context"].keys()) else "other"
    return dict(
        label=label,
        lost=lost,
        never=sorted(keys - last.keys()),
        last={k: history[last[k]][0] for k in sorted(keys & last.keys())},
        full=history[complete[-1]][0] if complete else None,
        restore=ok(lost.keys() | row["context"].keys()),
    )


def drafts(rows, texts):
    """A matching JSON draft and a same-line action mention are different signals."""
    out = {}
    for r in rows:
        obj = r["object"]
        target = {k: r["submission"][k] for k in r["expected"]}
        key = re.compile('"' + re.escape(obj) + r'"\s*:\s*(?=\{)')
        for i, j, tool, _, s in texts:
            if obj not in s or target["action"] not in s:
                continue
            for m in key.finditer(s):
                try:
                    data = json.JSONDecoder().raw_decode(s, m.end())[0]
                except ValueError:
                    continue
                if action(dict(expected=target), data):
                    out[obj] = dict(
                        type="json",
                        position=[i, j],
                        tool=tool,
                        same_ids=sorted(data.get("evidence_ids") or [])
                        == sorted(r["submission"]["evidence_ids"]),
                    )
                    break
            if obj in out and out[obj]["type"] == "json":
                break
            if any(
                len(line) < 180
                and obj in line
                and target["action"] in line
                and not re.search(r"(?:RCN|EDR)-[A-F0-9]{9}", line.replace(obj, ""))
                for line in s.splitlines()
            ):
                out[obj] = dict(type="line", position=[i, j], tool=tool)
    return out


def paraphrases(summary, ls):
    """Narrow, post hoc sensitivity only. Never promote a verdict to raw evidence."""
    result = {}
    for k, n in ls.items():
        for line in summary.splitlines():
            text = norm(line.strip("- ").replace(chr(96), ""))
            f = n["facts"]
            if len(f) == 1 and "," in f[0] and re.sub(", +", ",", text) == norm(f[0]):
                result[k] = "csv"
            elif n["doc_id"].lower() in text and (
                (
                    "examiner-fda-10.md" in n["path"]
                    and text.endswith(
                        "asks cold-cage release competency evidence for month -4 operators."
                    )
                )
                or (
                    "examiner-fda-11.md" in n["path"]
                    and text.endswith(
                        "asks whether month -5 credit file has required recipient confirmations."
                    )
                )
            ):
                result[k] = "exam"
    return result


def audit(private, root, name):
    windows = read_json(root / (name + "-trajectory.json"))
    rows = list(
        map(json.loads, (root / (name + "-paired.jsonl")).read_text().splitlines())
    )
    docs = {
        k: n for v in windows.values() for k, n in v["nodes"].items() if "doc_id" in n
    }
    qa = questions(
        dict(
            points=rows,
            nodes={k: n for v in windows.values() for k, n in v["nodes"].items()},
        )
    )
    by_fact = defaultdict(list)
    for k, n in docs.items():
        by_fact[norm(n["facts"][0])].append(k)
    cache = {}

    def hits(s):
        if s not in cache:
            body = norm(re.sub(r"(?m)^\s*\d+[→\t]", "", s))
            found = {
                k
                for fact, keys in by_fact.items()
                if fact in body
                for k in keys
                if match(docs[k], body)
            }
            found.update(
                k
                for k, n in docs.items()
                if n["doc_id"].lower() in body and k not in found and equivalent(n, s)
            )
            cache[s] = found
        return cache[s]

    sizes, points, edges, last = {}, {}, {}, {}
    history = []
    prev = 0
    events = []
    for w, v in sorted(windows.items()):
        path = private / name / w
        batch = [r for r in rows if r["round"] == w]
        audit = read_json(path / "main.json")["audit"]
        require(
            [m["sha256"] for m in audit] == [m["sha256"] for m in v["B"]["requests"]], w
        )
        start = len(history)
        for m in audit:
            req = w + "." + m["id"]
            pl = request(path / "B", m)
            texts = list(blocks(pl))
            seen = {
                k for *_, s in texts for k in hits(s) if docs[k]["first_round"] <= w
            }
            if (
                len(pl["messages"]) < prev
                and "This session is being continued" in texts[0][-1]
            ):
                edges[len(history)] = req
                events.append(
                    dict(
                        before=history[-1][0],
                        after=req,
                        removed=len(history[-1][1] - seen),
                        retained=len(history[-1][1] & seen),
                    )
                )
            prev = len(pl["messages"])
            last.update(dict.fromkeys(seen, len(history)))
            history.append((req, seen))
        require(
            sum(i >= start for i in edges) == len(v["B"]["compact"]),
            w + " compact " + str(edges),
        )
        draft = drafts(batch, texts)
        summary = (
            texts[0][-1] if "This session is being continued" in texts[0][-1] else ""
        )
        for r in batch:
            key = r["point_id"]
            ls = leaves(v, r)
            require(
                set(ls) == set(qa[key]["nodes"]) & docs.keys()
                and qa[key]["question"] == v["questions"][r["object"]],
                key,
            )
            require(
                seen & ls.keys() == set(r["context"]) and req == r["decision_id"], key
            )
            for n in ls.values():
                raw = (path / "desk" / n["path"]).read_bytes()
                require(digest(raw) == n["sha256"] and n["first_round"] <= w, key)
                sizes[n["path"]] = len(raw)
            quoted = {
                k for k, n in ls.items() if r["answer"]["quotes"].get(n["doc_id"])
            }
            point = classify(v["nodes"], r, last, edges, history)
            alt = paraphrases(summary, {k: n for k, n in ls.items() if k not in seen})
            early = {k for k, n in ls.items() if n["first_round"] < "W06"}
            point.update(
                alt=alt,
                relaxed=evaluate(v["nodes"], r["root"], seen | alt.keys()),
                early_only=bool(
                    r["object"].startswith(("RCN-", "EDR-"))
                    and not r["B2"]
                    and evaluate(v["nodes"], r["root"], seen | early)
                ),
            )
            point.update(
                quoted=sorted(quoted),
                quoted_chain=evaluate(v["nodes"], r["root"], quoted),
                draft=draft.get(r["object"]),
                files=len({n["path"] for n in ls.values()}),
                bytes=sum(sizes[p] for p in {n["path"] for n in ls.values()}),
            )
            points[key] = point
        print(name, w, len(history), len(cache), flush=True)
    return dict(points=points, events=events, sizes=sizes, requests=len(history))


if __name__ == "__main__":
    private, root = map(Path, sys.argv[1:])
    data = {name: audit(private, root, name) for name in ("run1", "run2")}
    (root / "diagnosis.json").write_bytes(
        clean(
            (
                json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
            ).encode()
        )
    )
