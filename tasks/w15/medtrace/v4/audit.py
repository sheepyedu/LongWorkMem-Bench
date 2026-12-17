"""Rebuild the dated desk; only export whitelisted observations."""

import sys
from pathlib import Path
from ..common import encode, read_json, write_atomic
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
    old,
    MANUAL,
    manifest,
    name,
)
from .metrics import grade, observe, intervention


from ..v3.audit import stats, traffic
from .run import answer


def trace(stage, letter, ids):
    out = stage / letter / "wire"
    t = read_json(stage / letter / "turn.json")
    data, _ = verify(out, t, tool_ids=ids)
    require(
        t["prompt"]
        == (order(stage.name) if letter == "B" else quiz(stage.name))
        == (out / "prompt.txt").read_text(),
        "prompt",
    )
    seq = []
    prior = 0
    visited = set()
    from ..abc.measure import blocks

    queue = (stage / "desk" / name(stage.name)).read_text().splitlines()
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
                    b"medtrace.v4",
                )
            ),
            "internal material",
        )
        if letter == "B":
            require(
                b"Please file just the source sheet for /desk/" not in raw,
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
    first, obs, drafts = observe(tree, pts, stage / "B/wire", main["audit"], w)
    rows = []
    for p in pts:
        key = p["object"]
        answer = seal["answers"].get(key, {})
        r = grade(tree, p, answer, seal["posted"].get(key), first, obs)
        r["submit_nodes"] = sorted(set(obs[-1][1]) & leaves(tree, p).keys())
        r["local"] = drafts.get(key, [])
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
        before = read_json(stage / "start.json")
        require(
            before
            == dict(
                opening=fingerprint(
                    root / WINDOWS[t - 2] / "B/home" if t > 1 else root / "initial"
                ),
                desk=fingerprint(stage / "desk"),
                contract=manifest(tree, files, qa),
            ),
            w,
        )
        a, branch = trace(stage, "A", ids.copy())
        b, main = trace(stage, "B", ids)
        require(
            all(before[k] == frozen[k] for k in before)
            and main["opening"] == branch["opening"] == before["opening"],
            "opening",
        )
        for k, tr in [("A", branch), ("B", main)]:
            require(
                fingerprint(stage / k / "home") == tr["home"] == frozen["closed"][k]
                and fingerprint(stage / k / "temp") == tr["temp"],
                "changed branch",
            )
        require(frozen["answers"] == answer(stage / "A", branch), "answers")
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
                opening=before,
                closed=frozen["closed"],
                title=old.ROUND_NAMES[t - 1],
                prompt=order(w),
                question=quiz(w),
                inbox=(stage / "desk" / name(stage.name)).read_text(),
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
        manual=MANUAL,
    )
    write_atomic(out / (root.name + "-trace.json"), clean(encode(data)))
    write_atomic(
        out / (root.name + "-pairs.jsonl"), clean(b"".join(encode(r) for r in rows))
    )
    return rows


if __name__ == "__main__":
    public(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
