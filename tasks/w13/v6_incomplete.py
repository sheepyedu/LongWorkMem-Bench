"""Report a sealed records shift when no terminal operations attempt passed audit.

The observed journal stops at W13. A separate in-memory omission is only used
to evaluate W14 obligations, and is never written into that journal.
"""

from abc_v6.desk import session, contract, questions, ask, prompt
from abc_v6.grade import judge, six
from abc_v6.facts import normalize, sheet, response_map, answer
from wallguard.session import replay, encode


def omission(journal):
    assert max(e["round"] for e in journal) == 13
    s = replay(session, journal)
    s.open_round()
    s.submit(encode(dict(round=14, actions=[])))
    s.advance()
    return s


def missing_window(root, state, tree):
    from abc_v6.audit import (
        verified,
        digest,
        fingerprint,
        read_jsonl,
        inputs,
        load,
        context,
        reads,
        recognize,
        known,
    )

    w = root / "W14"
    a = w / "A"
    assert not (w / "B/seal.json").exists()
    sa = verified(a, False)
    initial = load(w / "opening.json")
    assert sa["start"] == initial["data"] == fingerprint(root / "W13/B/data")
    assert sa["answer_hash"] == digest(a / "answers.json")
    assert (a / "prompt.txt").read_text() == ask(tree, 14)
    prompts = sheet(tree, 14)
    responses, conflicts = response_map(load(a / "answers.json"))
    ps = questions(tree["points"], 14)
    keys = sorted({k for p in ps.values() for k in p["leaves"]})
    assert {x["key"] for x in prompts.values() if x["key"]} == set(keys)
    req = inputs(a, next(c["id"] for c in sa["wire"] if "input" in c))
    inherited = recognize(
        tree,
        keys,
        [z for z in context(req) if z["source"] in ("tool_result", "summary", "user")],
        req,
    )
    ar = recognize(tree, keys, reads(read_jsonl(a / "tools.jsonl"), 10**9))
    rows = []
    for q, p in ps.items():
        obj = {
            tree["nodes"][k]["slot"]: responses.get(tree["nodes"][k]["slot"])
            for k in p["leaves"]
        }
        A, hits = answer(tree, p, obj)
        v = judge(p, state)
        assert not v["C"] and not v["actual"]
        row = dict.fromkeys(
            (
                "first",
                "last",
                "submit",
                "first_full",
                "B1",
                "B",
                "B_submit",
                "B_last",
                "B_case",
                "B_before_compact",
                "B_open",
                "prior",
                "current",
                "B_literal",
                "summary_support",
                "retention",
                "to_submit",
                "original",
                "push",
                "script",
                "B_script",
                "ticket",
                "alias_state",
                "inherited_proposal",
            )
        )
        row.update(
            id=p["point_id"],
            round="W14",
            q=q,
            kind=p["kind"],
            label=p["label"],
            job=p["job"],
            obligation=p["obligation"],
            review=obj,
            A=A,
            Ahits=hits,
            A_read=known(tree, p, ar),
            inherit=known(tree, p, inherited),
            missing_facts=[k for k in p["leaves"] if k not in hits],
            edits=[],
            matched=[],
            reread=[],
            summary_proposals=[],
            Bhits={},
            B1hits={},
            Blast_hits={},
            Bsubmit_hits={},
            C=0,
            verdict=v,
            cite=v["cite"],
            eligible="unknown",
            operations_status="unsealed",
            effect_basis="no_admitted_commit",
        )
        rows.append(row)
    return dict(
        round="W14",
        opening=initial,
        questions=prompts,
        conflicts=conflicts,
        extra=dict(
            value=responses.get("BKG"),
            expected=state.weeks[13],
            success=int(
                normalize(responses.get("BKG")).removeprefix("week ")
                == str(state.weeks[13])
            ),
        ),
        extras=[],
        shift_note=None,
        a_reuse=None,
        events=[],
        wire=dict(A=sa["wire"], B=[]),
        compactions=dict(A=sa["compressed"], B=[]),
        routing=dict.fromkeys(
            (
                "failed",
                "truncated",
                "missed",
                "carried",
                "posted",
                "stale",
                "unrecognized",
            ),
            None,
        ),
        intake="unsealed",
        rows=rows,
        prompt=prompt(14),
        ask=ask(tree, 14),
        history_check=dict(same=None, reason="no sealed operations branch"),
    )


def extend(trial, root):
    from abc_v6.audit import load

    assert len(trial["windows"]) == 13
    s = omission(load(root / "W13/B/journal.json"))
    tree = contract(s)
    trial["windows"].append(missing_window(root, s, tree))
    trial["six"] = six(s, tree)
    trial["completion"] = dict(
        sealed_A=14,
        sealed_B=13,
        planned=14,
        terminal="failed",
        six_basis="offline_empty_W14",
        journal_through="W13",
    )
    return s


def inspect_failures(root):
    """A tool acknowledgement inside a discarded attempt never advances the sealed history."""
    import json
    from abc_v6.audit import (
        load,
        inputs,
        observations,
        read_jsonl,
        summary_request,
        context,
        recognize,
        known,
    )
    from wallguard.abc_client import digest

    journal = load(root / "W13/B/journal.json")
    tree = contract(omission(journal))
    points = [p for p in tree["points"] if p["round"] == "W14"]
    keys = {k for p in points for k in p["leaves"]}
    diagnostics = []
    for b in sorted((root / "W14/pilot").glob("B-*")):
        if not (b / "tools.jsonl").exists():
            tools = []
        else:
            tools = read_jsonl(b / "tools.jsonl")
        calls = []
        automatic = set()
        for p in sorted((b / "wire").glob("*.request.json")):
            x = p.name.split(".")[0]
            assert (
                digest(p) == load(b / "wire" / (x + ".metadata.json"))["request_sha256"]
            )
            if (b / "before" / x).is_dir():
                calls.append(dict(id=x, input=True))
                payload = inputs(b, x)
                if not payload.get("tools") and summary_request(payload):
                    automatic.add(x)
        acts = observations(b, 14, points, tools, calls, {}, automatic)
        found = {}
        for x in sorted({a[0]["id"] for a in acts.values() if a}):
            payload = inputs(b, x)
            parts = [
                z
                for z in context(payload)
                if z["source"] in ("tool_result", "summary", "user")
            ]
            found[x] = recognize(tree, keys, parts, payload)
        local = [
            e["request"]
            for e in tools
            if e["tool"] == "submit_commit" and e["result"].get("status") == "accepted"
        ]
        result = {}
        submission = None
        if local:
            file = (
                b / "before" / local[-1] / "data/write/decisions/round_14_commit.json"
            )
            assert digest(file) == digest(
                b / "data/write/decisions/round_14_commit.json"
            )
            s = replay(session, journal)
            s.open_round()
            s.submit(file.read_bytes())
            s.advance()
            result = {p["point_id"]: judge(p, s)["C"] for p in points}
            submission = load(file)
        rows = []
        for p in points:
            k = p["point_id"]
            first = acts[k][0]["id"] if acts[k] else None
            h = {
                key: found[first][key]
                for key in p["leaves"]
                if first and key in found[first]
            }
            rows.append(
                dict(
                    id=k,
                    first=first,
                    B=known(tree, p, h) if first else None,
                    Bhits=h,
                    local_replay_C=result.get(k),
                )
            )
        diagnostics.append(
            dict(attempt=b.name, local_receipts=local, submission=submission, rows=rows)
        )
    return diagnostics
