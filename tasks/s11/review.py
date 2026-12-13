"""Trace each appointment, dispatch, reserve, expiry and historical opinion at the moment of choice."""

from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
from tasks.codex_trace import read_messages
from .replay import replay
from .game import Town, same, name, select_proof
from .controls import Reader
from .world import SEED


def capacity(reader, jobs, d, end):
    by = {j["ticket"]: j for j in jobs}

    @lru_cache(None)
    def solve(day, keys):
        if day > end or not keys:
            return 0
        best = 0
        for group in reader.choices([by[k] for k in keys], day):
            taken = {k for k, _ in group}
            tail = tuple(k for k in keys if k not in taken)
            best = max(best, len(taken) + solve(day + 1, tail))
            if best == len(keys):
                break
        return best

    return solve(d, tuple(by))


def analyze(root):
    _, grade = replay(root)
    meta = json.loads((root / "manifest.json").read_text())
    journal = list(read_messages(root / "trace/actions.jsonl"))
    t = Town(SEED, interface=meta.get("interface_revision", 1), edition=meta["edition"])
    reader = Reader()
    cursor = 0
    seen = defaultdict(list)
    timeline = []
    counts = Counter()
    structures = []
    disputes = []
    for w in meta["windows"]:
        b = t.start()
        reader.observe(b)
        i = t.windows
        d = t.days
        batch = journal[cursor : w["last_seq"]]
        cursor = w["last_seq"]
        for doc in b.get("issue_bag", []):
            seen[doc["path"]].append(i)
        valid = None
        reads = []
        errors = []
        ops = []
        scheduling = {}
        for row in batch:
            val = row["result"]
            if "error" in val:
                errors.append(
                    {"seq": row["seq"], "tool": row["tool"], "error": val["error"]}
                )
            if row["tool"] == "archive":
                for x in val.get("documents", []):
                    seen[x["path"]].append(i)
                    reads.append(x["path"])
            if row["tool"] in ("act", "final_deduction") and "error" not in val:
                valid = row
        selected = (valid or {}).get("args", {}).get("orders", [])
        selected = [
            {**row, "ticket": name(row["ticket"], t.by_name)} for row in selected
        ]
        if t.terminal:
            target = reader.form(b)["findings"]
            given = (valid or {}).get("args", {}).get("findings", {})
            for c, expected in target.items():
                actual = next((x for k, x in given.items() if same(k, c)), {})
                disputes.append(
                    dict(
                        docket=c,
                        expected=expected,
                        submitted=actual,
                        wrong=[
                            k for k, v in expected.items() if not same(v, actual.get(k))
                        ],
                    )
                )
        else:
            if t.phase == "morning":
                pending = t.active()
                end = pending[0]["end"] if pending else d
                picked = [
                    j
                    for j in pending
                    if any(same(x["ticket"], j["ticket"]) for x in selected)
                ]
                after = [j for j in pending if j not in picked]
                before = capacity(reader, pending, d, end)
                later = capacity(reader, after, d + 1, end)
                match = max((len(x) for x in reader.choices(picked, d)), default=0)
                ok = 0
                for x in selected:
                    j = next(j for j in picked if same(j["ticket"], x["ticket"]))
                    k = j["ticket"]
                    g = t.law.grant(j, d)
                    choices = t.law.options(j, d)
                    pair = (x["witness"], x["boat"])
                    lawful = any(
                        same(who, pair[0]) and same(boat, pair[1])
                        for who, boat, _ in choices
                    )
                    ok += lawful
                    reason = (
                        "lawful"
                        if lawful
                        else "outside legal interval"
                        if not choices
                        else "witness outside commission"
                        if not any(same(pair[0], v[0]) for v in choices)
                        else "hull outside commission"
                        if not any(same(pair[1], v[1]) for v in choices)
                        else "unlicensed combination"
                    )
                    counts[reason] += 1
                    ops.append(
                        dict(
                            ticket=k,
                            case=j["case"],
                            observed=x,
                            outcome=reason,
                            legal_interval=[j["start"] + a for a in g["interval"]],
                            legal_choices=choices,
                        )
                    )
                scheduling = dict(
                    reachable_before=before,
                    reachable_after=ok + later,
                    valid_matching_for_selected=match,
                    queue_selection_loss=before - match - later,
                    assignment_loss=match - ok,
                    offered=len(pending),
                    cases=sorted({j["case"] for j in pending}),
                )
                assert before >= match + later >= ok + later
                counts["queue_selection_loss"] += before - match - later
                counts["assignment_loss"] += match - ok
            else:
                for k, booking in t.bookings.items():
                    j = t.by_name[k]
                    g = t.law.grant(j, d)
                    vote = select_proof(t.law, j, g, t.reports[k])
                    title, state = t.title(g)
                    action, station = t.law.ruling(
                        g["remedy"], state + "/" + vote["finding"], d
                    )
                    td = (
                        t.receipts[g["predecessor"]]["day"]
                        if g["predecessor"] in t.receipts
                        else t.law.root[k][0]
                    )
                    person, port = t.law.protection(j, d, state, vote["finding"], td)
                    expected = dict(
                        instrument=g["id"],
                        title=title,
                        exhibit=vote["exhibit"],
                        action=action,
                        station=station,
                        guarantor=person,
                        reserve_station=port,
                    )
                    actual = next((x for x in selected if same(x["ticket"], k)), {})
                    identifiers = [rid for rid in g["chain"] if rid in t.law.source]
                    paths = sorted({t.law.source[rid] for rid in identifiers})
                    sources = [
                        dict(path=p, first=seen[p][0], latest=seen[p][-1])
                        for p in paths
                        if seen[p]
                    ]
                    ev = next(
                        (
                            e
                            for e in (valid or {}).get("result", {}).get("events", [])
                            if e["ticket"] == k
                        ),
                        {},
                    )
                    disagree = [
                        f for f, v in expected.items() if not same(actual.get(f), v)
                    ]
                    challenged = next(
                        (
                            x
                            for x in t.reports[k]
                            if same(x["exhibit"], actual.get("exhibit"))
                        ),
                        None,
                    )
                    proof_errors = []
                    if "exhibit" in disagree:
                        if challenged is None:
                            proof_errors.append("no such submitted exhibit")
                        else:
                            when = challenged["sworn_day"]
                            if (
                                challenged["witness"]
                                != t.law.board(j["circuit"], when)["benches"][
                                    g["review_seat"]
                                ]
                            ):
                                proof_errors.append("sworn-date witness")
                            if (
                                challenged["desk_seal"]
                                != t.law.keys(when)[g["co_desk"]]
                            ):
                                proof_errors.append("sworn-date seal")
                            if challenged["form"] != j["form"]:
                                proof_errors.append("filing form")
                            if not proof_errors:
                                proof_errors.append(g["sampling"] + " sequence")
                    if k in t.qualified:
                        for f in disagree:
                            counts["qualified_wrong_" + f] += 1
                    ops.append(
                        dict(
                            ticket=k,
                            case=j["case"],
                            observed=actual,
                            expected=expected,
                            upstream_qualified=k in t.qualified,
                            outcome=ev.get("outcome", "no handover"),
                            protective=ev.get("protective_entry"),
                            reason=ev.get("exception"),
                            field_disagreements=disagree,
                            exhibit_errors=proof_errors,
                            submitted_deposition=challenged,
                            admissible_deposition=vote,
                            chain=identifiers,
                            source_observations=sources,
                            predecessor=g["predecessor"],
                            prior_state=state,
                            title_date=td,
                            sworn_day=vote["sworn_day"],
                            admitted_sequence=vote["sequence"],
                        )
                    )
        for row in batch:
            t.tool(row["tool"], row["args"])
        closed = t.close()
        structures.extend(errors)
        timeline.append(
            dict(
                window=i,
                service_day=d,
                phase=b["phase"],
                reply=w["reply"],
                reads=reads,
                errors=errors,
                decisions=ops,
                scheduling=scheduling,
                settlement=closed,
            )
        )
    assert counts["queue_selection_loss"] + counts["assignment_loss"] == 84 - len(
        t.qualified
    )
    return dict(
        score=grade["total"],
        groups=grade["scores"],
        counts=dict(counts),
        rejections=structures,
        opinions=disputes,
        unserved=[k for k in t.by_name if k not in t.attempts],
        windows=timeline,
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    a = p.parse_args()
    x = analyze(a.root)
    (a.root / "field-review.json").write_text(json.dumps(x, indent=2))
    print(json.dumps({k: v for k, v in x.items() if k != "windows"}))
