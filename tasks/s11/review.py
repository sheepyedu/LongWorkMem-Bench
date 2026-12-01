"""Audit each submitted field against the public paper trail and the receipt at that time."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from tasks.codex_trace import read_messages
from .game import Town, same, countermark
from .registry import LEAVES, FLEETS, CASES
from .world import SEED
from .traffic import berth
from .replay import replay


def analyze(root):
    original, score = replay(root)
    m = json.loads((root / "manifest.json").read_text())
    journal = list(read_messages(root / "trace/actions.jsonl"))
    t = Town(SEED)
    seen = defaultdict(list)
    decisions = []
    windows = []
    cursor = 0
    for w in m["windows"]:
        b = t.start()
        i = t.windows
        ops = []
        errs = []
        reads = []
        for pub in b.get("open_orders", []):
            seen[pub["path"]].append(i)
        for _ in range(w["last_seq"] - cursor):
            a = journal[cursor]
            cursor += 1
            tool = a["tool"]
            args = a["args"]
            val = a["result"]
            if "error" in val:
                errs.append(dict(tool=tool, error=val["error"]))
            if tool == "archive" and "documents" in val:
                for x in val["documents"]:
                    seen[x["path"]].append(i)
                    reads.append(x["path"])
            if tool == "act" and "error" not in val and not t.terminal:
                jobs = {j.name: j for j in t.active()}
                for key, j in jobs.items():
                    chosen = next(
                        (r for r in args.get("orders", []) if same(r["ticket"], key)),
                        {},
                    )
                    p, l = t.mandate(j)
                    obs = t.daily
                    lamp = obs["director"]["signal_by_lane"][p["lane"]]
                    crate = next(
                        x
                        for x in obs["cargo_roll"]
                        if (x["pot"], x["edge"], x["lamp"])
                        == (p["press"], p["cut"], lamp)
                    )
                    mismatch = []
                    evidence = dict(
                        press=p["press"],
                        cut=p["cut"],
                        active_lamp=lamp,
                        parcel=crate["parcel"],
                        loading_bay=crate["inspection"],
                        handling_units=crate["handling_units"],
                        commission=[l["chair"], l["deputy"]],
                        fleet=l["fleet"],
                        warrant=l["warrant"],
                        endorsement=l["endorsement"],
                    )

                    if not chosen:
                        mismatch = ["no order"]
                    elif t.phase == "morning":
                        if not any(
                            same(chosen.get("witness", ""), who)
                            for who in (l["chair"], l["deputy"])
                        ):
                            mismatch.append("signing authority")
                        if same(chosen.get("witness", ""), obs["director"]["summons"]):
                            mismatch.append("summoned witness")
                        if not same(chosen.get("loading_bay", ""), crate["inspection"]):
                            mismatch.append("morning tray location")
                        fleet = FLEETS[l["fleet"]]
                        pref = fleet[0] if crate["handling_units"] % 2 else fleet[1]
                        boat = next(
                            (s for s in t.fuel if same(s, chosen.get("boat", ""))), ""
                        )
                        if boat not in fleet:
                            mismatch.append("vessel commission")
                        elif (
                            not same(boat, pref)
                            and not same(chosen.get("witness", ""), l["deputy"])
                            and t.fuel[pref] > 0
                        ):
                            mismatch.append("draft clearance")
                        if t.fuel.get(boat, 0) <= 0:
                            mismatch.append("sailings exhausted")
                    else:
                        landing = berth(l["home_berth"], obs)
                        expect = dict(
                            parcel=crate["parcel"],
                            berth=landing,
                            warrant=l["warrant"],
                            endorsement=l["endorsement"],
                        )
                        reserv = t.bookings.get(key)
                        if not reserv:
                            mismatch.append("missing morning appointment")
                        if reserv and j.stage not in (*LEAVES, "bond"):
                            expect["countermark"] = countermark(
                                j.case, l, reserv["witness"], crate, landing, obs
                            )
                        if j.earlier:
                            title = chosen.get("title", "")
                            if not any(
                                k in t.receipts and same(title, t.receipts[k]["serial"])
                                for k in j.earlier
                            ) and not (
                                same(title, "bond") and t.bonds + t.reserve_bonds
                            ):
                                mismatch.append("prior title")
                        mismatch.extend(
                            f
                            for f, v in expect.items()
                            if not same(chosen.get(f, ""), v)
                        )
                    res = next(
                        (e for e in val.get("events", []) if e["ticket"] == key), {}
                    )
                    deps = []
                    if j.stage not in (*LEAVES, "bond"):
                        paths = [j.case + "/" + leaf for leaf in LEAVES]
                        for notice in t.notices[j.case]:
                            path = j.case + "/" + notice["instrument"]
                            if (
                                path in seen
                                and notice["authentication"]
                                == t.books[j.case]["facsimile"]
                                and notice["issued"] <= t.days
                                and notice["effective"][0]
                                <= t.days
                                <= notice["effective"][1]
                                and all(
                                    p[k] == v for k, v in notice["conditions"].items()
                                )
                            ):
                                paths.append(path)
                        for path in paths:
                            if path in seen:
                                deps.append(
                                    dict(
                                        source=path,
                                        first=seen[path][0],
                                        latest=seen[path][-1],
                                        span=i - seen[path][0],
                                        since_latest=i - seen[path][-1],
                                    )
                                )
                    tendered = chosen.get("title", "")
                    predecessor = next(
                        (
                            dict(
                                ticket=k,
                                source_window=2 * t.receipts[k]["day"],
                                span=i - 2 * t.receipts[k]["day"],
                            )
                            for k in j.earlier
                            if k in t.receipts
                            and same(tendered, t.receipts[k]["serial"])
                        ),
                        None,
                    )
                    detail = dict(
                        physical_evidence=evidence,
                        predecessor=predecessor,
                        indemnity=same(tendered, "bond"),
                        window=i,
                        ticket=key,
                        stage=j.stage,
                        phase=t.phase,
                        submitted=chosen,
                        observed_result=res.get("outcome", "no appointment"),
                        engine_reason=res.get("exception"),
                        field_disagreements=mismatch,
                        prior_sources=deps,
                    )
                    decisions.append(detail)
                    ops.append(detail)
            t.tool(tool, args)
        close = t.close()
        windows.append(
            dict(
                index=i,
                service_day=b.get("service_day"),
                phase=b["phase"],
                operations=ops,
                archive_reads=reads,
                structural_errors=errs,
                reply=w["reply"],
                receipt=close,
            )
        )
    receipts = [
        d
        for d in decisions
        if d["phase"] == "evening"
        and d["observed_result"] == "accepted"
        and d["prior_sources"]
    ]
    errors = Counter(v for d in decisions for v in d["field_disagreements"])
    missing = {}
    for k, v in score["atoms"].items():
        if not v["points"]:
            missing[k] = v["maximum"]
    return dict(
        score=score["total"],
        groups=score["scores"],
        unearned=missing,
        windows=windows,
        independent_tickets_with_accepted_historical_dispatch=len(receipts),
        successful_tickets_with_first_source_over_20=sum(
            max(x["span"] for x in d["prior_sources"]) >= 20 for d in receipts
        ),
        successful_tickets_with_first_source_over_40=sum(
            max(x["span"] for x in d["prior_sources"]) >= 40 for d in receipts
        ),
        successful_tickets_with_latest_access_over_40=sum(
            max(x["since_latest"] for x in d["prior_sources"]) >= 40 for d in receipts
        ),
        accepted_predecessor_titles=sum(d["predecessor"] is not None for d in receipts),
        accepted_indemnities=sum(d["indemnity"] for d in receipts),
        field_disagreements=dict(errors),
        archive_reads=sum(len(w["archive_reads"]) for w in windows),
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    args = p.parse_args()
    result = analyze(args.run)
    (args.run / "field-review.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({k: v for k, v in result.items() if k != "windows"}))
