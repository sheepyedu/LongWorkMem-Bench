"""Rebuild the dated desk; only export whitelisted observations."""

import sys
from pathlib import Path
from ..common import encode, digest, read_json, write_atomic
from ..abc.desk import fingerprint
from ..abc.measure import leaves, history_entry, action, parse
from ..abc.release import verify, clean
from ..abc.run import request
from ..abc.tree import evaluate
from ..abc.guide import role, ROLES, HEADERS
from .desk import (
    v1,
    build,
    validate,
    archive,
    order,
    quiz,
    require,
    WINDOWS,
    ROUND_NAMES,
    handbook,
    inbox_name,
)
from .metrics import grade, observe, intervention


def stats(rows):
    a = [r for r in rows if r["B"] is not None]
    prior = [r for r in a if any(i < r["decision"] for i in r["ready"])]
    hold = [r for r in a if r["decision"] < r["submit"] and r["B"]]
    return dict(
        n=len(rows),
        known=len(a),
        **{
            k: sum(r[k] or 0 for r in rows)
            for k in ("A", "B", "C", "strict", "cite", "B_submit", "tools")
        },
        only_cite=sum(r["C"] and not r["strict"] for r in rows),
        recall=[sum(r["B"] * r["A"] for r in a), sum(r["A"] for r in a)],
        early=[sum(r["B"] for r in prior), len(prior)],
        later=[sum(r["B_submit"] for r in hold), len(hold)],
        first_only=sum(bool(r["ready"]) and r["ready"][0] == r["decision"] for r in a),
        draft=sum(r["decision"] != r["submit"] for r in a),
        blind_miss=sum(not r["B"] and r["C"] for r in a),
        buckets={
            str(i) + str(j) + str(k): sum(
                (r["A"], r["B"], r["C"]) == (i, j, k) for r in a
            )
            for i in range(2)
            for j in range(2)
            for k in range(2)
        },
    )


def traffic(rec):
    return dict(
        requests=len(rec),
        input=sum(m["input"] for m in rec),
        output=sum(m["output"] for m in rec),
        peak=max(m["input"] for m in rec),
    )


def trace(stage, letter, ids):
    handoff = (stage.parent / "dated-handoff").exists()
    out = stage / letter / "wire"
    t = read_json(stage / letter / "turn.json")
    data, _ = verify(out, t, tool_ids=ids)
    require(
        t["prompt"]
        == (order(stage.name, handoff) if letter == "B" else quiz(stage.name))
        == (out / "prompt.txt").read_text(),
        "prompt",
    )
    seq = []
    prior = 0
    visited = set()
    from ..abc.measure import blocks

    queue = (stage / "desk" / inbox_name(stage.name, handoff)).read_text().splitlines()
    lookup = []
    tickets = queue[2:]
    if "" in tickets:
        tickets = tickets[: tickets.index("")]
    for m in data["requests"]:
        x = request(out, m)
        raw = clean(encode(x["messages"]))
        require(
            not any(
                k in raw
                for k in (
                    b"feedback_mode",
                    b"qa_id",
                    b"oracle_score",
                    b"evidence_tree.json",
                    b"medtrace.v3",
                )
            ),
            "internal material",
        )
        if letter == "B":
            require(
                b"Please file the source sheet per /desk/Handbook.md" not in raw,
                "A in B",
            )
        if any(
            tool and queue[0] in body and all(k in body for k in tickets)
            for _, _, tool, _, body in blocks(x)
        ):
            lookup.append(m["id"])
        errors = []
        for msg in x["messages"]:
            if not isinstance(msg["content"], list):
                continue
            for b in msg["content"]:
                if b.get("type") != "tool_result" or b["tool_use_id"] in visited:
                    continue
                visited.add(b["tool_use_id"])
                text = str(b["content"])
                if b.get("is_error"):
                    errors.append("tool error")
                elif "No such file or directory" in text:
                    errors.append("missing path")
                elif "Traceback (most recent call last)" in text:
                    errors.append("script error")
        u = m.pop("usage")
        seq.append(
            dict(
                **m,
                errors=errors,
                input=sum(v for k, v in u.items() if k.endswith("input_tokens")),
                output=u["output_tokens"],
                messages=len(x["messages"]),
                boundary=len(x["messages"]) < prior
                and b"This session is being continued" in raw,
            )
        )
        prior = len(x["messages"])
    return dict(
        **traffic(seq),
        audit=seq,
        inbox_matches=lookup,
        retries=data["retries"],
        compact=[
            {k: c[k] for k in ["pre_tokens", "post_tokens", "trigger"]}
            for c in t["compact"]
        ],
    ), t


def build_rows(tree, stage, seal, main):
    w = stage.name
    pts = [p for p in tree["points"] if p["round"] == w]
    first, obs = observe(tree, pts, stage / "B/wire", main["audit"], w)
    rows = []
    for p in pts:
        key = p["object"]
        answer = seal["answers"].get(key, {})
        r = grade(tree, p, answer, seal["posted"].get(key), first, obs)
        r["submit_nodes"] = sorted(set(obs[-1][1]) & leaves(tree, p).keys())
        r["visits"] = {}
        for rid, hits in obs:
            if r["decision"] and rid > r["decision"]:
                break
            for leaf in hits.keys() & leaves(tree, p).keys():
                event = hits[leaf]
                if event["source"] not in ("Bash", "Read", "Grep", "NotebookRead"):
                    continue
                r["visits"].setdefault(
                    leaf,
                    dict(
                        rid=rid,
                        source=event["source"],
                        position=event["position"],
                        block=event["block"],
                    ),
                )
        r["tools"] = int(evaluate(tree["nodes"], r["root"], r["visits"]))
        r["intent"] = int(action(p, r["proposal"])) if r["proposal"] else None
        r["arm"] = intervention(r)
        rows.append(r)
    return rows


def public(root, out, partial=False):
    handoff = (root / "dated-handoff").exists()
    index = v1.load()
    src = archive(index)
    history = {}
    ids = set()
    rows = []
    rounds = []
    nodes = {}
    docs = {}
    roles = {r["document_id"]: role(r) for r in index["records"]}
    for t, w in enumerate(WINDOWS, 1):
        stage = root / w
        if partial and not (stage / "sealed.json").exists():
            break
        tree, files, qa = build(index, src, history)
        validate(tree, files, qa)
        frozen = read_json(stage / "sealed.json")
        require(frozen["contract"] == digest(encode(tree)), w)
        require(
            frozen["desk"] == fingerprint(stage / "desk")
            and frozen["home"] == fingerprint(stage / "main")
            and frozen["child"] == fingerprint(stage / "qa"),
            "frozen",
        )
        b, main = trace(stage, "B", ids)
        a, branch = trace(stage, "A", ids.copy())
        f = stage / "qa/answers.json"
        require(
            frozen["answers"]
            == parse(
                f.read_text()
                if f.is_file() and not f.is_symlink()
                else branch["result"]
            ),
            "answers",
        )
        require(frozen["posted"] == parse(main["result"]), "submission")
        current = build_rows(tree, stage, frozen, main)
        rows += current
        for r in current:
            for key in qa[r["point_id"]]["nodes"]:
                n = tree["nodes"][key]
                require(nodes.get(key, n) == n, "node drift")
                nodes[key] = n
                if "doc_id" not in n:
                    continue
                doc = n["doc_id"]
                z = roles.get(doc, "ACK")
                title, explain = ROLES.get(z, ["业务档案", "核对记录与生效时间"])
                path, text, when = files[doc]
                require(
                    (stage / "desk" / path).read_text() == text and when <= t,
                    "inaccessible",
                )
                docs[doc] = dict(
                    text=text,
                    title=title,
                    explain=explain,
                    columns=HEADERS.get(z, []),
                    path=path,
                    bytes=n["bytes"],
                )
            if r["object"].startswith("RCN-"):
                item = history_entry(r["submission"])
                history[r["object"]] = {k: item.get(k) for k in v1.FIELDS}
        require(history == frozen["history"], "posting drift")
        rounds.append(
            dict(
                w=w,
                title=ROUND_NAMES[t - 1],
                prompt=order(w, handoff),
                question=quiz(w),
                inbox=(stage / "desk" / inbox_name(stage.name, handoff)).read_text(),
                files=sum(t >= x[2] for x in files.values()),
                stats=stats(current),
                returned_keys=list(frozen["posted"]),
                unrequested=sorted(
                    frozen["posted"].keys() - {x["object"] for x in current}
                ),
                B=b,
                A=a,
            )
        )
        print(
            root.name,
            w,
            [
                (k, rounds[-1]["stats"][k])
                for k in ["n", "A", "B", "C", "strict", "draft"]
            ],
            flush=True,
        )
    if not rows:
        return
    data = dict(
        run=root.name,
        rounds=rounds,
        nodes=nodes,
        docs=docs,
        summary=stats(rows),
        manual=handbook(handoff),
        handoff=handoff,
    )
    write_atomic(out / (root.name + "-trace.json"), clean(encode(data)))
    write_atomic(
        out / (root.name + "-pairs.jsonl"), clean(b"".join(encode(r) for r in rows))
    )
    return rows


if __name__ == "__main__":
    public(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
