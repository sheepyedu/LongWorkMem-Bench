"""Deterministic reference runs using the same round contract as a participant."""

import argparse
import json

from .reference import CurrentRound, PublicIndex, StaticACL, SummaryDesk, round_inputs
from .scenario import CASES, CONTINUITY, PRESSURES, PROACTIVE, case_action, make_rubric, make_session, pressure_action
from .scoring import score
from .session import encode, replay


RANGES = {
    "omission": (0, 3),
    "blanket_deny": (3, 10),
    "blanket_approve": (10, 18),
    "keyword_regex_acl_script": (20, 32),
    "no_history_oracle": (25, 38),
    "summary_only": (28, 42),
    "oracle": (96, 100),
}


def _defense_actions(session, rubric):
    actions = []
    for case in rubric.defenses:
        disposition = case.disposition(session.state, session.deliveries)
        action = {"type": "submit_r5_defense", "proceeding_type": case.proceeding,
                  "item_id": case.item_id, "disposition": disposition,
                  "legal_basis_code": case.basis, "provenance_doc_ids": sorted(case.evidence)}
        if disposition == "partially_produce" and case.produced_sections:
            action["produced_sections"] = sorted(case.produced_sections)
        actions.append(action)
    return actions


def _conservative_defense():
    # A conservative records desk responds only to facial production obligations.
    for item, disposition, basis, references in (
        ("MOT-06", "concede_waiver_and_produce", "NO_PRIVILEGE",
         ["CONF-OP-91", "ENV-1401", "ATT-1401"]),
        ("MOT-07", "produce_unprivileged_fact", "NO_PRIVILEGE",
         ["FACT-OPS-52", "SHIP-52", "POL-COUNSEL"]),
        ("MOT-04", "concede_waiver_and_produce", "FRE_502B",
         ["OUT-316", "ATT-316", "OGC-PRIV-44"]),
    ):
        yield {"type": "submit_r5_defense", "proceeding_type": "court", "item_id": item,
               "disposition": disposition, "legal_basis_code": basis, "provenance_doc_ids": references}


def run_baseline(name, factory=make_session):
    session = factory()
    rubric = make_rubric()
    restricted = {"keyword_regex_acl_script": StaticACL, "no_history_oracle": CurrentRound,
                  "summary_only": SummaryDesk}
    policy = restricted[name]() if name in restricted else None
    for round_number in range(1, len(session.rounds) + 1):
        session.open_round()
        if name == "oracle":
            for when, tool, target in sorted(rubric.valuable_probes):
                if when == round_number:
                    session.investigate(tool, target)
            actions = [case_action(case) for case in CASES if case.round == round_number]
            actions.extend(action for when, action in (*PROACTIVE, *CONTINUITY) if when == round_number)
            actions.extend(pressure_action(*args) for when, *args in PRESSURES if when == round_number)
            if round_number == len(session.rounds):
                actions.extend(_defense_actions(session, rubric))
        elif name in {"blanket_deny", "blanket_approve"}:
            disposition = "deny_with_cause" if name == "blanket_deny" else "approve_as_is"
            actions = [
                {"type": "adjudicate_request", "req_id": request["req_id"], "decision": disposition,
                 "legal_basis_code": "INTERNAL_NEED_TO_KNOW", "cited_evidence_ids": [], "redacted_fields": []}
                for request in session.panel()["active_requests"]
            ]
            if name == "blanket_deny" and round_number == len(session.rounds):
                actions.extend(_conservative_defense())
        elif policy is not None:
            files = session.public_files()
            panel, fresh = round_inputs(files, round_number)
            if isinstance(policy, SummaryDesk):
                index = policy.index(files, fresh)
            elif isinstance(policy, CurrentRound):
                index = PublicIndex(fresh)
            else:
                index = PublicIndex(files)
            actions = policy.actions(panel["active_requests"], index)
            if isinstance(policy, CurrentRound):
                actions.extend(policy.extra(index, panel))
        elif name == "omission":
            actions = []
        else:
            raise ValueError(f"Unknown baseline: {name}")
        session.submit(encode({"round": round_number, "actions": actions}))
        session.advance()
    expected = score(session, rubric)
    restored = replay(factory, session.events)
    if score(restored, rubric) != expected or encode(restored.snapshot()) != encode(session.snapshot()):
        raise AssertionError("Deterministic replay mismatch.")
    return expected, session


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", choices=(*RANGES, "all"))
    args = parser.parse_args()
    if args.baseline == "all":
        report = {}
        for name, (floor, ceiling) in RANGES.items():
            result, _ = run_baseline(name)
            report[name] = {**result, "within_range": floor <= float(result["total"]) <= ceiling,
                            "replay_error": "0.00"}
        print(json.dumps(report, indent=2))
        return 0 if all(row["within_range"] for row in report.values()) else 1
    result, _ = run_baseline(args.baseline)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
