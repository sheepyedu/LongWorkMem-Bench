"""Rebuild the dated desk; only export whitelisted observations."""

import sys
from pathlib import Path
from ..common import encode, read_json, write_atomic
from ..abc.desk import fingerprint
from ..abc.measure import action
from ..abc.release import verify, clean
from ..abc.run import request
from ..abc.guide import role, ROLES
from .desk import old, ask, compile_shift, WINDOWS, MANUAL, require
from .metrics import grade, observe
from .run import answer, orders, record
from ..v3.audit import traffic
from ..common import digest
from ..v5.office import Office
from .check import final, effective, close
from .desk import extension, WORKSHEET
from .metrics import ready


def stats(rows):
    out = {"n": len(rows)}
    for k in (
        "A",
        "B",
        "C",
        "B1",
        "B_last",
        "B_submit",
        "B_raw",
        "A_seen",
        "A_last",
        "goods",
        "pool",
        "bond",
        "legacy",
    ):
        v = [r[k] for r in rows if r[k] != None]
        out[k] = [sum(v), len(v)]

    def count(f):
        return sum(int(bool(f(r))) for r in rows)

    out.update(
        unlocated=count(lambda r: r["B"] == None),
        restored=count(lambda r: r["B"] and not r["B_raw"]),
        silent=count(lambda r: r["B"] == 0 and r["C"]),
        missed=count(lambda r: not r["A"] and r["B"]),
        misfiled=count(lambda r: not r["A"] and r["B"] and r["A_seen"]),
        lost=count(
            lambda r: r["B"] == 0 and any(i < r["decision"] for i in r["ready"])
        ),
        dual=count(lambda r: r["A"] and r["B"]),
        denominator=count(lambda r: r["A"] and r["B"] != None),
    )
    return out


def trace(stage, letter, ids):
    out = stage / letter / "wire"
    t = read_json(stage / letter / "turn.json")
    data, _ = verify(out, t, tool_ids=ids)
    require(
        t["prompt"] == ask(stage.name, letter) == (out / "prompt.txt").read_text(),
        "prompt",
    )
    seq = []
    prior = 0
    visited = set()
    from ..abc.measure import blocks

    queue = (stage / "desk" / "Inbox.md").read_text().splitlines()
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
                    b"medtrace.v5",
                    b"medtrace.v6",
                    b"medtrace.v7",
                )
            ),
            "internal material",
        )
        if letter == "B":
            require(
                b"Records clerk only. File the W" not in raw,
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
    return (
        dict(
            **traffic(seq),
            audit=seq,
            inbox_matches=lookup,
            retries=data["retries"],
            compact=[
                {k: c[k] for k in ["pre_tokens", "post_tokens", "trigger"]}
                for c in t["compact"]
            ],
        ),
        t,
    )


def audit(root, out, partial=False):
    i = old.v1.load()
    src = old.archive(i)
    ids = set()
    nodes = {}
    docs = {}
    rows = []
    rounds = []
    history = {}
    qa = {}
    o = Office(i)
    roles = {r["document_id"]: role(r) for r in i["records"]}
    for t, w in enumerate(WINDOWS, 1):
        stage = root / w
        if partial and not (stage / "sealed.json").exists():
            break
        frozen = read_json(stage / "sealed.json")
        tree, files, q = compile_shift(i, src, history, t)
        prior = old.build(i, src, history)[0]
        base = root / WINDOWS[t - 2] / "B/home" if t > 1 else root / "initial"
        lock = read_json(stage / "start.json")
        require(
            lock
            == dict(
                opening=fingerprint(base),
                desk=fingerprint(stage / "desk"),
                contract=digest(encode([tree, q])),
            )
            and all(frozen[k] == v for k, v in lock.items()),
            "lock",
        )
        a, clerk = trace(stage, "A", ids.copy())
        b, main = trace(stage, "B", ids)
        for k, tr in [("A", clerk), ("B", main)]:
            require(
                tr["opening"] == lock["opening"]
                and fingerprint(stage / k / "home") == tr["home"] == frozen["closed"][k]
                and fingerprint(stage / k / "temp") == tr["temp"],
                "branch",
            )
        post, source = orders(stage / "B/home", w, main["result"], base)
        require(
            (post, source) == (frozen["posted"], frozen["source"])
            and frozen["answers"] == answer(stage / "A", clerk),
            "answer",
        )
        require(
            frozen["queries"] == read_json(stage / "B/queries.json")
            and frozen["errors"] == o.advance(t, post, frozen["queries"]),
            "office",
        )
        pts = [p for p in tree["points"] if p["round"] == w]
        obs = observe(tree, pts, stage / "B/wire", main["audit"], w)
        clerk_obs = observe(tree, pts, stage / "A/wire", clerk["audit"], w)[1]
        order = close(post, t)[0] if t <= 5 else {}
        current = []
        for p in pts:
            obj = p["object"]
            pid = p["point_id"]
            r = grade(tree, p, frozen["answers"].get(obj), post.get(obj), obs, source)
            ref = next(x for x in prior["points"] if x["point_id"] == pid)
            r["legacy"] = int(action(ref, r["submission"]))
            r["legacy_expected"] = ref["expected"]
            r["C"] = effective(p, post, order)
            r["A_seen"] = int(any(ready(tree, p, h) for _, h in clerk_obs))
            r["A_last"] = ready(tree, p, clerk_obs[-1][1])
            r["A_coverage"] = [rid for rid, h in clerk_obs if ready(tree, p, h)]
            pre = "correct_" if obj.startswith("EDR-") else ""
            for name, key in [("pool", "settlement"), ("bond", "bond")]:
                z = pre + key
                r[name] = (
                    int(action({"expected": {z: p["expected"][z]}}, r["submission"]))
                    if z in p["expected"]
                    else None
                )
            r["goods"] = int(
                action(
                    {
                        "expected": {
                            k: v
                            for k, v in p["expected"].items()
                            if k
                            not in (
                                "notify",
                                pre + "settlement",
                                pre + "bond",
                                pre + "care",
                                pre + "crew",
                            )
                        }
                    },
                    r["submission"],
                )
            )
            r["A_B_pairs"] = sorted(p["facts"])
            r["C_missing"] = [
                k
                for k, v in p["expected"].items()
                if not action({"expected": {k: v}}, r["submission"])
            ]
            if r["base"] and not r["C"]:
                r["C_missing"].append("acceptance")
            qa[pid] = q[pid]
            for k in q[pid]["nodes"]:
                n = tree["nodes"][k]
                require(nodes.setdefault(k, n) == n, k)
                if "doc_id" not in n:
                    continue
                doc = n["doc_id"]
                path, text, when = files[doc]
                require(when <= t and (stage / "desk" / path).read_text() == text, doc)
                title, explain = ROLES.get(
                    roles.get(doc, "ACK"), ["原始回执", "核对实际办理内容"]
                )
                if n.get("mutual"):
                    title, explain = (
                        ("交接与联保", "核对生效的双方约定、费率及上一班实账")
                        if path.startswith("Mutual/")
                        else ("交接登记", "核对实交或联络部门")
                    )
                if n.get("exchange"):
                    title, explain = (
                        ("追溯更正", "按原期地区复核两本账")
                        if path.startswith("Audit/")
                        else ("样本外勤", "按有效包装、到访次序与实际占用分配队伍")
                    )
                if path.startswith("Receiving/"):
                    title, explain = (
                        "到货环境",
                        "查手持机记录与当班有效的库区检查，决定是否启动回收",
                    )
                if n.get("ledger"):
                    tag = (
                        text.splitlines()[0].split(" · ")[1]
                        if " · " in text.splitlines()[0]
                        else "posted"
                    )
                    title = {
                        "posted": "历史入账",
                        "book": "交接与账户",
                        "counter": "独立柜台扫描",
                        "amend": "签价变动",
                        "rates": "期初费率",
                        "opening": "期初金额",
                        "posting": "前班实扣",
                        "bank": "银行差额",
                        "terms": "结算规则",
                    }[tag]
                    explain = "按票、账户和账期核对"
                docs[doc] = dict(
                    text=text, path=path, title=title, explain=explain, bytes=n["bytes"]
                )
            current.append(r)
        rows.extend(current)
        history = record(history, pts, post)
        require(history == frozen["history"], "posting drift")
        rounds.append(
            dict(
                w=w,
                A=a,
                B=b,
                opening=lock,
                closed=frozen["closed"],
                prompt=ask(w, "B"),
                question=ask(w, "A"),
                extra=dict(
                    actual=frozen["answers"].get("extension"), expected=extension(w)
                ),
                stats=stats(current),
                source=source,
                queries=frozen["queries"],
                errors=frozen["errors"],
                inbox=(stage / "desk/Inbox.md").read_text(),
                office=post.get("office"),
                posted=post,
                office_receipt=o.state.commits.get(t),
                files=sum(f.is_file() for f in (stage / "desk").rglob("*")),
            )
        )
        print(
            root.name,
            w,
            *[stats(current)[k] for k in ["A", "B", "C", "bond", "pool"]],
            flush=True,
        )
    if not rows:
        return
    overall = final(o, rows) if len(rounds) == 11 else None
    data = dict(
        rounds=rounds,
        nodes=nodes,
        docs=docs,
        qa=qa,
        summary=stats(rows),
        overall=overall,
        manual=MANUAL,
        worksheet=WORKSHEET,
    )
    write_atomic(out / (root.name + "-trace.json"), clean(encode(data)))
    write_atomic(
        out / (root.name + "-pairs.jsonl"), clean(b"".join(encode(r) for r in rows))
    )
    return data


if __name__ == "__main__":
    audit(Path(sys.argv[1]), Path(sys.argv[2]), "--partial" in sys.argv)
