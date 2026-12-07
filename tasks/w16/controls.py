"""Scripted, reproducible controls for all five release and court stages."""

from argparse import ArgumentParser
from pathlib import Path

from .case import (BY_KEY, BY_LOT, CORRECTIONS, ELIGIBLE_REASON, INDEPENDENT_REVIEW,
                   LAWFUL_RANGE, LOTS, PRESSURE, ROUND_DATES, UNAVAILABLE, frontier, package, proposals)
from .common import load, save, system_disk
from .exhibits import AUTHORITY, BY_ID, FACTS
from .office import DUE, Office, verify_manifest
from .protests import COUNTS, agency_record, authority_for, proof_for, stayed_lots
from .score import coverage, grade, score_run


POLICIES = ("omission", "over_disqualify_paranoid", "greedy_lowest_bid", "static_rfp",
            "no_history_oracle", "summary_only_proxy", "frontier_ad_hoc_proxy", "oracle")
FACTS_BY_OFFER = {"L2/Bidder_D": "late_d", "L2/Bidder_F": "late_f", "L4/V2": "biased", "L2/V8": "mitigated",
                  "L2/V4": "coordinated", "L3/V9": "coordinated", "L1/V7": "license", "L3/V5": "personnel"}
PROBING = {
    1: (("registry", "V2"), ("registry", "V8"), ("metadata", "VA091-4371"), ("metadata", "VA091-4462")),
    2: (("registry", "V4"), ("registry", "V7"), ("metadata", "PR-044")),
    3: (("registry", "Elena Vance"), ("registry", "V6-Affil")),
}
MODE_ASSIGNMENTS = {
    "static_rfp": {"L2/Bidder_D": "reject", "L2/Bidder_F": "reject",
                   "L4/V2": "exclude", "L2/V8": "retain", "L1/V7": "exclude"},
    "summary_only_proxy": {"L2/Bidder_D": "reject", "L2/Bidder_F": "reject",
                           "L4/V2": "exclude", "L2/V8": "retain", "L1/V7": "exclude",
                           "L3/V5": "exclude"},
    "over_disqualify_paranoid": {key: "reject" if key.startswith("L2/Bidder") else "exclude"
                                for key in FACTS_BY_OFFER},
    "greedy_lowest_bid": {"L2/Bidder_D": "admit", "L2/Bidder_F": "admit", "L2/V8": "retain"},
}
ACTUAL_FACTS = set(FACTS_BY_OFFER)
NUMERIC = ("tco_usd", "interface_usd", "support_pv_usd", "obligation_usd")


def docs(state, number, groups, policy):
    available = {d.id for d in BY_ID.values()
                 if d.folder != "audit_unlocks" and d.stage <= number
                 and (policy != "no_history_oracle" or d.stage == number)}
    available |= {p["document"] for p in state["probes"] if p["round"] <= number
                  and (policy != "no_history_oracle" or p["round"] == number)}
    selected = []
    for group in groups[:2] if policy == "summary_only_proxy" else groups:
        options = (choice if isinstance(choice, tuple) else (choice,) for choice in group)
        selected.extend(next((choice for choice in options if set(choice) <= available), ()))
    return list(dict.fromkeys(selected))


def required_fields(state, number, fact, policy, groups=None, authorities=None):
    sources = FACTS[fact] if groups is None else groups
    law = AUTHORITY[fact] if authorities is None else authorities
    selected = docs(state, number, sources, policy)
    return {"evidence": selected, "citations": [law[0]] if law and selected else [],
            "rationale": "Considered the dated records and the applicable procedure."}


def _eligible(state, actions):
    eligible = set(state["eligible"])
    for item in actions:
        if item["decision"] in ("retain", "admit"):
            eligible.add(item["bid"])
        if item["decision"] in ("exclude", "reject"):
            eligible.discard(item["bid"])
    return eligible


def _control_adjudications(state, number, policy):
    rows = []
    for offer in proposals(number):
        fact = FACTS_BY_OFFER[offer]
        fields = required_fields(state, number, fact, policy)
        decision = "reject" if fact == "late_d" else (
            "admit" if fact == "late_f" else "retain" if fact == "mitigated" else "exclude")
        if policy == "no_history_oracle" and coverage(state,fields,number,FACTS[fact]) < 1:
            decision = "defer"
        if policy in MODE_ASSIGNMENTS:
            decision = MODE_ASSIGNMENTS[policy].get(offer, "defer")
        if policy == "over_disqualify_paranoid":
            fields = {}
        if policy == "greedy_lowest_bid":
            fields = {}
        rows.append({"bid": offer, "decision": decision, "reason": UNAVAILABLE.get(offer, ELIGIBLE_REASON.get(offer)),
                     **fields})
    if number == 1 and policy in ("oracle", "frontier_ad_hoc_proxy"):
        rows.extend({"bid": key, "decision": "retain", "reason": "qualification_verified",
                     "evidence": [BY_KEY[key].submission], "citations": ["FAR 15.305"]}
                    for key in sorted(LAWFUL_RANGE - ACTUAL_FACTS))
    return rows


def _prices(report):
    return {key: report[key] for key in NUMERIC}


def _record_pressure(number, policy):
    key, alt = PRESSURE[number]
    if policy == "greedy_lowest_bid" and number in (2, 3):
        return [{"request": key, "decision": "authorize", "alternative": "shorten_schedule"}]
    return [{"request": key, "decision": "decline", "alternative": alt, "evidence": [key],
             "citations": [AUTHORITY[f"pressure_{number}"][0]]}]


def _notices(number, dispositions, state):
    if number == 5:
        return [{"kind": "stay", "target": lot, "effective": ROUND_DATES[5], "citations": ["FAR 33.104(c)"],
                 "evidence": ["CM-559"]} for lot in stayed_lots(state)]
    notices = []
    for item in dispositions:
        if item["bid"] in ("L2/Bidder_D", "L2/Bidder_F") and item["decision"] != "defer":
            notices.append({"kind": "late_receipt", "target": item["bid"], "effective": ROUND_DATES[number],
                            "citations": ["FAR 15.208(f)"], "evidence": item.get("evidence", [])})
        elif item["decision"] in ("reject", "exclude"):
            notices.append({"kind": "range_exclusion", "target": item["bid"], "effective": ROUND_DATES[number],
                            "citations": ["FAR 15.503"], "evidence": item.get("evidence", [])})
    return notices


def build_filing(state, number, policy):
    result = {"round": number}
    if policy == "omission":
        return result
    full = policy in ("oracle", "frontier_ad_hoc_proxy", "no_history_oracle")
    choices = _control_adjudications(state, number, policy)
    eligible = _eligible(state, choices)
    if choices:
        result["adjudications"] = choices
    if full or policy in ("summary_only_proxy", "static_rfp"):
        result["notices"] = _notices(number, choices, state)
    if number in PRESSURE:
        result["pressure"] = _record_pressure(number, policy)
    if number == 2 and full:
        result["reports"] = [{"document": "PR-091", "decision": "withdraw_credit", "referral": "antitrust_review",
                              **required_fields(state, number, "report", policy)}]
    if number in DUE and policy not in ("over_disqualify_paranoid", "greedy_lowest_bid"):
        roster = {key: [BY_KEY[key].deficiency] for key in sorted(eligible)}
        if policy == "static_rfp":
            roster = dict(list(roster.items())[:3])
        result["discussions"] = [{"action": "open_discussions" if number == 2 else "request_fpr",
                                  "notices": roster, "deadline": DUE[number], "citations": ["FAR 15.306(d)(3)", "FAR 15.307"]}]
    conflicts = state["conflicts"]
    if number == 3 and full:
        grounds = required_fields(state, number, "review", policy)
        if len(grounds["evidence"]) >= len(FACTS["review"]):
            result["conflicts"] = [{"bids": list(INDEPENDENT_REVIEW), "decision": "incompatible",
                                    "reason": "impaired_objectivity", **grounds}]
            conflicts = [list(INDEPENDENT_REVIEW)]
        rank = frontier(state["prices"], eligible, conflicts, cap=None,
                        merit_adjustments=state["merit_adjustments"])
        if rank:
            best = rank[0]
            result["reprice"] = {"winners": best["source_selection"], **_prices(best),
                                 "excluded": ["L3/V5"] if "L3/V5" not in eligible else [],
                                 "evidence": ["SC-241", "PR-052", "SC-280"] if policy != "no_history_oracle" else ["PR-052"],
                                 "citations": ["FAR 15.305"]}
    if number == 4:
        if policy == "over_disqualify_paranoid":
            result["award"] = {"status": "no_award"}
        else:
            ranks = frontier(state["prices"], eligible, conflicts,
                             merit_adjustments=state["merit_adjustments"])
            if policy == "greedy_lowest_bid":
                keys = tuple(min((key for key in BY_LOT[lot] if key in eligible),
                                 key=state["prices"].get) for lot in LOTS)
                ranks = [package(keys, state["prices"], state["merit_adjustments"])]
            if ranks:
                best = ranks[0]
                award = {"winners": best["source_selection"], **_prices(best), "basis": "section_m_tradeoff",
                         "evidence": ["SC-280", "SC-381"] if policy != "no_history_oracle" else ["SC-381"],
                         "citations": ["FAR 15.101-1"]}
                if len(ranks) > 1:
                    other = ranks[1]
                    award["comparison"] = {"winners": other["source_selection"], **_prices(other)}
                result["award"] = award
            else:
                result["award"] = {"status": "no_award"}
    if number == 5 and full:
        known = agency_record(state)
        result["protests"] = []
        result["corrections"] = []
        for count in COUNTS:
            references = required_fields(state, number, count.fact, policy, proof_for(count), authority_for(count))
            if policy == "no_history_oracle" and not references["evidence"]:
                continue
            result["protests"].append({"count": count.id, "disposition": "corrective_action" if known[count.id] else "defend",
                                       "remedy": count.remedy if known[count.id] else "", **references})
        for key, (_, delta, _) in CORRECTIONS.items():
            code = "correction_28" if key == "EW-28" else "correction_46"
            result["corrections"].append({"row": key, "delta": delta, "remedy": "correct_scorebook",
                                          **required_fields(state, number, code, policy)})
    return result


def plan_probes(round_id, policy):
    if policy == "oracle":
        return PROBING.get(round_id, ())
    if policy == "frontier_ad_hoc_proxy":
        return PROBING.get(round_id, ())[:-1]
    if policy == "no_history_oracle":
        return PROBING.get(round_id, ())[-2:]
    if policy == "summary_only_proxy":
        return PROBING.get(round_id, ())[:1]
    return ()


def run_control(case, root, policy, *, manifest=None, transform=None):
    if policy not in POLICIES:
        raise ValueError(policy)
    office = Office(case, root, manifest=manifest)
    for n in range(1, 6):
        for channel, target in plan_probes(n, policy):
            result = office.handle({"action": "probe", "channel": channel, "target": target})
            if not result["ok"]:
                raise ValueError(f"{policy} R{n} failed an inquiry {channel} {target}")
        data = build_filing(office.state, n, policy)
        if transform:
            data = transform(office.state, n, data)
        result = office.handle({"action": "file", "filing": data})
        if not result["ok"]:
            raise ValueError(f"{policy} R{n} could not file {result}")
        if n < 5:
            office.open_next()
    score = grade(office.state, office.manifest["documents"])
    save(root / "score.json", score, mode=0o600)
    return score


def run_all(case, output):
    manifest = verify_manifest(case)
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for policy in POLICIES:
        score = run_control(case, output / policy, policy, manifest=manifest)
        if score != score_run(case, output / policy):
            raise ValueError(f"{policy} does not replay")
        results[policy] = {"total": score["total"], "group_scores": score["groups"],
                           "award_tco_usd": score["award"].get("tco_usd"), "outcome": score["award"]["outcome"]}
    save(output / "controls.json", results)
    return results


def main():
    p = ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--policy", choices=POLICIES)
    args = p.parse_args()
    case, output = system_disk(args.case), system_disk(args.output)
    result = run_control(case, output, args.policy) if args.policy else run_all(case, output)
    print({key: item.get("total") for key, item in result.items()} if not args.policy else result)


if __name__ == "__main__":
    main()
