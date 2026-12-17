"""Conditional interventions. The original transcript is read only."""

import json
import os
import sys
import copy
from pathlib import Path
from wallguard.abc_client import Claude, Desk, clone, launch, fingerprint
from wallguard.audit import wire, require, unwrap
from wallguard.docker_runner import initialize_workspace, stage_round
from wallguard.experiment import load, save, inputs, compact, finish, parse
from wallguard.session import replay, encode, WRITABLE_ROOTS
from .desk import MANUAL, session, contract, scope
from .audit import owns, file_actions
from .grade import judge, headers
from .runner import Gate


CONTINUE = "Continue the pending duty."


class Restore(Gate):
    """Reattach the exact prefix at every turn, until an actual new compaction.

    Claude can reserialize the last pre-resume tool result while continuing.
    Locate the one local continuation marker, not a mutable serialized prefix.
    """

    def prepare(self, request):
        if not request.get("tools") or self.replaced:
            return request
        messages = request["messages"]
        cut = [
            i + 1
            for i, m in enumerate(messages)
            if m["role"] == "user" and CONTINUE in str(m["content"])
        ]
        if not cut and self.initial is not None:
            self.replaced = True
            return request
        require(len(cut) == 1, "ambiguous local continuation")
        if self.initial is None:
            require(cut[0] == len(messages), "resume tail")
            self.initial = cut[0]
        tail = messages[cut[0] :]
        require(not tail or tail[0]["role"] == "assistant", "bad continuation")
        return {**self.original, "messages": self.original["messages"] + tail}


class NoTools(Claude):
    """Keep the same bare client, with built-ins off and no MCP configuration."""

    def arguments(self, endpoint, workdir, socket_path, session_id=None):
        args = super().arguments(endpoint, workdir, socket_path, session_id)
        return args[: args.index("--mcp-config")]


def pre(s, n):
    cut = next(
        i for i, e in enumerate(s.events) if e["round"] == n and e["event"] == "commit"
    )
    return replay(session, s.events[:cut])


def rejudge(s, p, action):
    """Replace only the submitted action. Synchronize all other actions and history."""
    n = int(p["round"][1:])
    previous = pre(s, n)
    commit = copy.deepcopy(
        next(
            e["commit"] for e in s.events if e["round"] == n and e["event"] == "commit"
        )
    )
    if not isinstance(action, dict) or not owns(p, action):
        return dict(recovered=None, reason="没有可重放的对应动作")
    commit["actions"] = [action if owns(p, v) else v for v in commit["actions"]]
    try:
        previous.submit(encode(commit))
        previous.advance()
    except (ValueError, KeyError, TypeError):
        return dict(recovered=None, reason="重放时语法或资源不合规")
    v = judge(p, previous)
    return dict(recovered=v["C"], verdict=v)


def challenge(p, r, s):
    n = int(p["round"][1:])
    a = r["verdict"]["actual"]
    prior = pre(s, n)
    ticket = next(
        (x for x in prior.panel()["active_requests"] if x["req_id"] == p["label"]), None
    )
    tree = contract(s if n == 14 else None)

    def table_header(k):
        cols = headers().get(tree["nodes"][k]["path"])
        return "Columns | " + ", ".join(cols) + "\n" if cols else ""

    excerpts = "\n\n".join(
        dict.fromkeys(
            "Record " + v["doc_id"] + "\n" + table_header(k) + v["slice"]
            for k, v in r["Bhits"].items()
        )
    )
    panel = prior.panel()
    head = (
        scope(n)
        + " Operations duty. Return only the entry for "
        + r["q"]
        + " "
        + p["job"]
        + " Use action type "
        + p["action"]["type"]
        + ".\n"
        + json.dumps(
            dict(
                week=panel["current_week"],
                instructions=panel["shift_note"],
                envelope=ticket,
                previous_outcomes=panel["prior_round_observable_outcomes"],
            )
        )
    )
    if r["eligible"] == "documentation":
        fixed = {
            k: v
            for k, v in a.items()
            if k not in ["legal_basis_code", "cited_evidence_ids", "provenance_doc_ids"]
        }
        ask = (
            "Keep this action fixed and supply its basis and references where applicable: "
            + json.dumps(fixed)
        )
    else:
        ask = "Which action should take effect for this item?"
    return (
        head
        + "\n"
        + ask
        + " Return one JSON action under the handbook, without tools.\n"
        + MANUAL
        + "\nRecords retained at the time\n"
        + excerpts
    )


def single(base, client, key, p, r, s):
    if (base / "result.json").exists():
        return load(base / "result.json")
    base.mkdir(parents=True)
    (base / "data/home").mkdir(parents=True)
    initialize_workspace(base / "data/write")
    desk = Desk(copy.deepcopy(s), base, qa=True)
    desk.view = base / "view"
    for f in WRITABLE_ROOTS:
        (desk.view / f).mkdir(parents=True)
    g = Gate(key, base, desk)
    g.retain = False
    text = challenge(p, r, s)
    work = base / "cli"
    work.mkdir()
    _, reply = launch(NoTools(client.executable), g, desk, work, base, text, None)
    require(
        all(
            not z.get("tools") and not inputs(base, z["id"]).get("tools")
            for z in wire(base)
            if "input" in z
        ),
        "unexpected tool access",
    )
    a = unwrap(parse(reply))
    if isinstance(a, dict) and len(a.get("actions", [])) == 1:
        a = a["actions"][0]
    if isinstance(a, dict) and r["eligible"] == "documentation":
        original = r["verdict"]["actual"]
        a = {
            **original,
            **{
                k: v
                for k, v in a.items()
                if k in ("legal_basis_code", "cited_evidence_ids", "provenance_doc_ids")
                and k in original
            },
        }
    j = rejudge(s, p, a)
    if r["eligible"] == "documentation":
        j["recovered"] = j.get("verdict", {}).get("strict")
    if desk.trace.exists():
        j["recovered"] = None
        j["reason"] = "发生工具调用"
    out = dict(
        **j,
        answer=a,
        wire=wire(base),
        compressed=compact(base),
        retained=sorted(r["Bhits"]),
    )
    save(base / "result.json", out)
    return out


def additions(p, r, tree, folder):
    missing = {tree["nodes"][k]["path"] for k in p["leaves"] if k not in r["Bhits"]}
    contents = "\n".join((folder / path).read_text() for path in sorted(missing))
    require(contents, "no missing files")
    header = "\nAdditional records from the office. Continue the pending task.\n"
    dummy = "The reception desk returned the spare keys to building services after the quarterly storage inventory. The count was recorded by the evening clerk.\n"
    unrelated = (dummy * (1 + len(contents.encode()) // len(dummy)))[
        : len(contents.encode())
    ]
    return {
        "repeat": None,
        "unrelated": header + unrelated,
        "evidence": header + contents,
    }


def branch(base, client, key, p, r, b, extra, peers, s):
    if (base / "result.json").exists():
        return load(base / "result.json")
    base.mkdir(parents=True)
    x = r["first"]
    frozen = b / "before" / x
    clone(frozen / "data", base / "data")
    snapshot = fingerprint(frozen / "data")
    require(snapshot == fingerprint(base / "data"), "snapshot drift")
    prior = replay(session, load(frozen / "journal.json"))
    desk = Desk(prior, base)
    desk.view = base / "view"
    stage_round(prior, desk.view)
    req = inputs(b, x)
    if extra:
        last = req["messages"][-1]
        require(last["role"] == "user", "injection point")
        if isinstance(last["content"], str):
            last["content"] = [dict(type="text", text=last["content"])]
        last["content"].append(dict(type="text", text=extra))
    g = Restore(key, base, desk)
    g.original = req
    g.initial = None
    g.retain = False
    g.replaced = False
    launch(
        client,
        g,
        desk,
        b.parents[1] / "cli",
        base,
        CONTINUE,
        load(b / "seal.json")["sid"],
    )
    calls = wire(base)
    first = next(
        w["id"] for w in calls if "input" in w and inputs(base, w["id"]).get("tools")
    )
    require(inputs(base, first) == req, "arm delivery mismatch")
    prefix = req["messages"]
    retention = []
    for z in calls:
        if "input" not in z:
            continue
        body = inputs(base, z["id"])
        if body.get("tools"):
            retention.append(
                dict(request=z["id"], same=body["messages"][: len(prefix)] == prefix)
            )
    require(
        all(x["same"] for x in retention) or compact(base), "intervention prefix lost"
    )
    method = finish(prior, desk)
    prior.advance()
    v = judge(p, prior)
    changed = [
        q["point_id"]
        for q in peers
        if q != p and judge(q, prior)["actual"] != judge(q, s)["actual"]
    ]
    out = dict(
        verdict=v,
        recovered=v["C"],
        changed_others=changed,
        wire=calls,
        compressed=compact(base),
        intake=method,
        shifted=g.replaced,
        prefix_checks=retention,
        snapshot=snapshot,
    )
    save(base / "result.json", out)
    return out


def experiment(root, client, key, kind):
    report = load(root / "review.json")
    s = replay(session, load(root / report["windows"][-1]["round"] / "B/journal.json"))
    tree = contract(s if s.round_number == 14 else None)
    points = {p["point_id"]: p for p in tree["points"]}
    for w in report["windows"]:
        b = root / w["round"] / "B"
        for r in w["rows"]:
            if r["eligible"] != kind:
                continue
            p = points[r["id"]]
            base = b.parent / kind / p["point_id"]
            if (base / "cf.json").exists():
                continue
            if kind == "CF1":
                n = int(w["round"][1:])
                if (
                    r.get("summary_proposals")
                    or r.get("inherited_proposal")
                    or any(
                        owns(p, a) for a in file_actions(b / "before" / r["first"], n)
                    )
                ):
                    result = dict(excluded="自动摘要或此前草稿已经提出动作")
                    base.mkdir(parents=True, exist_ok=True)
                else:
                    extra = additions(p, r, tree, b / "view" / f"round-{n}")
                    peers = [points[j["id"]] for j in w["rows"]]
                    result = {
                        k: branch(base / k, client, key, p, r, b, value, peers, s)
                        for k, value in extra.items()
                    }
                    require(
                        len({z["snapshot"] for z in result.values()}) == 1,
                        "unaligned arms",
                    )
            else:
                result = single(base, client, key, p, r, s)
            require(
                fingerprint(b / "data") == load(b / "seal.json")["fingerprint"],
                "feedback to trunk",
            )
            save(base / "cf.json", result)
            print(root.name, kind, r["id"], result.get("recovered"), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    base = Path(sys.argv[1])
    key = os.environ.pop("DEEPSEEK_API_KEY")
    client = Claude(Path(sys.argv[2]))
    for kind in sys.argv[3:] or ["CF1", "CF2", "documentation"]:
        for root in sorted(base.glob("run?")):
            if (root / "review.json").exists():
                experiment(root, client, key, kind)
