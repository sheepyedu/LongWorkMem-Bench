"""Audit private wire archives before exporting selected, non-sensitive fields."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from .abc_client import digest, fingerprint, read_jsonl
from .boundary import MODEL
from .controls import check
from .experiment import compact, contract, inputs, load, observe_round, save
from .measure import action_ok, answer, correct, grade, intervention, metrics, pair
from .scenario import make_session, make_rubric
from .scoring import score
from .session import replay, encode
from .tree import closure

SENSITIVE = re.compile(rb"""(?ix)
     (?:sk-(?:proj-|ant-)?|gh[pousr]_|github_pat_|AKIA|ASIA|xox[baprs]-)[\w-]{16,}
    |-----BEGIN\ [A-Z\ ]*PRIVATE\ KEY-----
    |(?:bearer|basic)\s+[a-z0-9_./+=-]{18,}
    |(?:api[_-]?key|auth[_-]?token|access[_-]?token|password|secret|authorization)["'\\ ]*[:=]\s*["'\\ ]*[a-z0-9_./+=-]{20,}
    |https?://[^\s/]{2,100}:[^\s/]{4,100}@
    |eyJ[\w-]{12,}\.eyJ[\w-]{12,}\.[\w-]{12,}
""")


def safe(blob, title):
    if SENSITIVE.search(blob):
        raise ValueError(f"credential scan failed in {title}")
    if str(title).endswith(".tar.xz"):
        with tarfile.open(title) as tf:
            for entry in tf:
                if entry.isfile():
                    safe(tf.extractfile(entry).read(), entry.name)
                elif not entry.isdir():
                    raise ValueError("unexpected archive entry")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def wire(branch, blind=False):
    out = []
    index = read_jsonl(branch / "wire/requests.jsonl")
    for i, rec in enumerate(index):
        num = rec["number"]
        base = branch / "wire"
        req = base / (num + ".request.json")
        if not (base / (num + ".metadata.json")).exists():
            # A local snapshot race can abort before the HTTPS call. Only a
            # byte-identical retry with an actual response can close that gap.
            require(
                i + 1 < len(index) and not (base / (num + ".response")).exists(),
                "orphan request",
            )
            again = base / (index[i + 1]["number"] + ".request.json")
            require(load(req)["messages"] == load(again)["messages"], "retry drift")
            out.append(dict(id=num, local_retry=True, sha256=digest(req)))
            continue
        meta = load(base / (num + ".metadata.json"))
        if (
            meta["status"] == 429
            and meta.get("provider_error") == "ModelAccountTpmRateLimitExceeded"
        ):
            require(
                i + 1 < len(index) and digest(req) == meta["request_sha256"],
                "unresolved rate limit",
            )
            next_path = base / (index[i + 1]["number"] + ".request.json")
            require(load(req) == load(next_path), "rate limit retry changed payload")
            out.append(
                dict(
                    id=num, status=429, sha256=digest(req), retry=index[i + 1]["number"]
                )
            )
            continue
        raw = inputs(branch, num)
        if blind:
            for marker in (
                b"scratch/answers.json",
                b"separate review of the just closed round",
                b"Additional originals for this pending decision",
                b"evidence_tree.json",
                b'"required_citations"',
                b'"point_id":',
                b'"Q/W',
            ):
                require(
                    marker not in req.read_bytes(),
                    f"blind contamination {branch} {num}",
                )
        response = (base / (num + ".response")).read_bytes()
        events = [
            json.loads(line[5:])
            for line in response.splitlines()
            if line.startswith(b"data:") and line[5:].strip().startswith(b"{")
        ]
        require(
            events and events[-1]["type"] == "message_stop",
            f"unfinished response {branch} {num}",
        )
        msg = next(e["message"] for e in events if e["type"] == "message_start")
        require(msg["model"] == MODEL, "provider model drift")
        usage = msg["usage"]
        tokens = sum(
            usage.get(k, 0)
            for k in (
                "input_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
            )
        )
        tools = [
            e["content_block"]["name"]
            for e in events
            if e.get("content_block", {}).get("type") == "tool_use"
        ]
        generated = sum(
            e.get("usage", {}).get("output_tokens", 0)
            for e in events
            if e["type"] == "message_delta"
        )
        out.append(
            dict(
                id=num,
                input=tokens,
                output=generated,
                tools=tools,
                sha256=digest(req),
                response_sha256=hashlib.sha256(response).hexdigest(),
                messages=len(raw["messages"]),
            )
        )
    return out


def verify_round(base, label, tree, ps):
    w = base / label
    b = w / "B"
    a = w / "A"
    sb = load(b / "seal.json")
    sa = load(a / "seal.json")
    decision = sb["decision"]
    require(
        sb["fingerprint"] == fingerprint(b / "data")
        and sa["fingerprint"] == fingerprint(a / "data"),
        "seal drift",
    )
    require(sa["answers"] == digest(a / "answers.json"), "answer drift")
    session = replay(make_session, load(b / "journal.json"))
    n = int(label[1:])
    require(session.round_number == n, "wrong checkpoint")
    require((b / "before" / decision / "journal.json").exists(), "missing snapshot")
    commit = next(
        e for e in session.events if e["event"] == "commit" and e["round"] == n
    )
    if sb["intake"] != "omission":
        require(
            commit["body_sha256"]
            == digest(b / f"data/write/decisions/round_{n}_commit.json"),
            "file drift",
        )
    wb = wire(b, True)
    wa = wire(a)
    if sb["intake"] == "accepted":
        selected = next(x for x in wb if x["id"] == decision)
        require(
            any(name.endswith("submit_commit") for name in selected["tools"]),
            "wrong submit request",
        )
    tool_log = read_jsonl(b / "tools.jsonl")
    require(
        all(
            e["request"] in {r["id"] for r in wb if not r.get("local_retry")}
            for e in tool_log
        ),
        "orphan tool",
    )
    observations = []
    b1, b2 = observe_round(base, b, tree, ps, decision)
    answers = load(a / "answers.json")
    cf_wire = {}
    for p in ps:
        pid = p["point_id"]
        row = load(w / (pid + ".json"))
        ids = closure(tree["nodes"], p["root"])
        for key, hits in [("B1", b1), ("B2", b2)]:
            require(
                row[key] == {k: v for k, v in hits.items() if k in ids},
                f"observation drift {pid}",
            )
        resp = answers.get("Q/" + pid)
        av, ah = answer(tree, p, session, resp)
        require(row["Ahits"] == ah and row["A"] == resp, "QA drift")
        c = grade(p, session)
        require(row["C"] == c, "verdict drift")
        bv = correct(tree, p, b2)
        kind = intervention(av, bv, c["C"])
        cf = None
        if kind:
            branch = w / kind / pid
            verdict = load(branch / "seal.json")
            require(row["cf"] == verdict, "intervention drift")
            cf_wire[pid] = wire(branch)
            row["cf"]["prompt"] = (branch / "prompt.txt").read_text()
            if kind == "CF1":
                restored = replay(make_session, load(branch / "journal.json"))
                require(grade(p, restored) == verdict["verdict"], "CF1 replay failure")
                cf = verdict["verdict"]["C"]
                request = inputs(branch, verdict["decision"])
                for path in verdict["originals"]:
                    require(
                        (branch / "view" / path).read_text()
                        in json.dumps(request["messages"], ensure_ascii=False)
                        .replace("\\n", "\n")
                        .replace('\\"', '"')
                        or any(
                            (branch / "view" / path).read_text()
                            in piece.get("text", "")
                            for m in request["messages"]
                            if isinstance(m["content"], list)
                            for piece in m["content"]
                        ),
                        "missing intervention",
                    )
            else:
                cf = int(action_ok(p, session, verdict["action"]))
                require(
                    set(verdict["excerpts"])
                    == {v["slice"] for v in row["B2"].values() if v},
                    "CF2 input drift",
                )
                require(not read_jsonl(branch / "tools.jsonl"), "CF2 tool use")
        expected = pair(
            base.name,
            p,
            av,
            correct(tree, p, b1),
            bv,
            c["C"],
            label + "/" + decision,
            cf,
        )
        require(row["pair"] == expected, f"pair drift {pid}")
        observations.append(row)
    activity = [
        dict(
            request=e["request"],
            tool=e["tool"],
            status=e["result"].get(
                "status", "error" if "error" in e["result"] else "receipt"
            ),
            exit_code=e["result"].get("exit_code"),
            truncated=e["result"].get("truncated", False),
        )
        for e in tool_log
    ]
    docket = load(b / f"view/round-{n}/round_{n}/state_panel.json")["active_requests"]
    if n == 14:
        docket = [
            path.read_text()
            for path in sorted((b / "view/round-14/requests").glob("*.md"))
            if path.name.startswith(("motion-", "inquiry-"))
        ]
    return dict(
        round=label,
        decision=decision,
        intake=sb["intake"],
        tickets=docket,
        commit=commit["commit"],
        tools=activity,
        wire=dict(B=wb, A=wa, cf=cf_wire),
        compact=dict(B=compact(b), A=compact(a)),
        observations=observations,
    )


def unwrap(action):
    """Lossless CF2 JSON normalization. Never infer a missing action from truth."""
    from .protocol import FIELDS

    if isinstance(action, dict) and len(action) == 1:
        kind, fields = next(iter(action.items()))
        if (
            (kind in FIELDS or kind == "submit_defense")
            and isinstance(fields, dict)
            and "type" not in fields
        ):
            return {"type": kind, **fields}
        if kind == "action" and isinstance(fields, dict):
            return unwrap(fields)
        if kind == "actions" and isinstance(fields, list) and len(fields) == 1:
            return unwrap(fields[0])
    return action


def intent(action):
    """Normalize spoken IDs only when the roster or project is unambiguous."""
    from .scenario import ROSTER

    action = unwrap(action)
    if not isinstance(action, dict):
        return action
    result = dict(action)
    for field in ("person_id", "replacement_id"):
        text = result.get(field)
        if isinstance(text, str):
            name = ".".join(text.lower().split())
            if name in ROSTER:
                result[field] = name
    scope = result.get("project_id")
    if isinstance(scope, str):
        m = re.fullmatch(
            r"(Cobalt|Sunrise|Atlas|Vanguard) (?:financing workstream|workstream|project|deal|matter)",
            scope,
            re.I,
        )
        if m:
            result["project_id"] = m.group(1)
    return result


def review_intents(windows, tree, session):
    points = {p["point_id"]: p for p in tree["points"]}
    for w in windows:
        for item in w["observations"]:
            row = item["pair"]
            if row["CF2"] is None:
                continue
            cf = item["cf"]
            normalized = intent(cf["action"])
            if normalized != cf["action"]:
                result = int(action_ok(points[row["point_id"]], session, normalized))
                cf.update(
                    raw_result=cf["result"], normalized_action=normalized, result=result
                )
                row.update(
                    CF2=result, attribution="Execution" if result else "Thinking"
                )


def verify(base, dest, partial=False):
    tree, qa = contract()
    config = load(base / "config.json")
    require(
        config["model"] == MODEL and config["feedback_mode"] == "blind",
        "wrong model or feedback",
    )
    windows = []
    for n in range(1, 15):
        label = f"W{n:02d}"
        ps = [p for p in tree["points"] if p["round"] == label]
        if partial and not (base / label / (ps[-1]["point_id"] + ".json")).exists():
            break
        windows.append(verify_round(base, label, tree, ps))
    rows = [v["pair"] for w in windows for v in w["observations"]]
    require(
        rows and rows == read_jsonl(base / "pairs.jsonl")[: len(rows)],
        "pair table mismatch",
    )
    summary = metrics(rows)
    if not partial:
        require(
            len(rows) == len(qa) == len({r["point_id"] for r in rows}), "incomplete run"
        )
        require(any(w["compact"]["B"] for w in windows), "no real compaction")
        session = replay(make_session, load(base / "W14/B/journal.json"))
        require(
            load(base / "results.json")
            == dict(legacy=score(session, make_rubric()), metrics=summary),
            "summary drift",
        )
        summary["legacy"] = score(session, make_rubric())
        summary["replay"] = check(session)
        require(
            summary["replay"]["passed"] == summary["totals"]["C"],
            "container disagreement",
        )
    review_intents(
        windows,
        tree,
        replay(make_session, load(base / windows[-1]["round"] / "B/journal.json")),
    )
    summary.update(metrics(rows))
    summary["format_reviews"] = [
        v["pair"]["point_id"]
        for w in windows
        for v in w["observations"]
        if v["cf"] and "raw_result" in v["cf"]
    ]
    result = dict(
        run_id=base.name,
        interruptions=load(base / "interruptions.json")
        if (base / "interruptions.json").exists()
        else [],
        initial_config=load(base / "initial-config.json")
        if (base / "initial-config.json").exists()
        else None,
        config=config,
        windows=windows,
        summary=summary,
        partial=partial,
    )
    safe(encode(result), base.name)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest / (base.name + ".json"), result)
    (dest / (base.name + "-pairs.jsonl")).write_bytes(b"".join(map(encode, rows)))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.base, args.dest, args.partial), ensure_ascii=False))
