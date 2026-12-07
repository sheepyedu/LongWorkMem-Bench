"""Reference and restricted-history controls for the dated procurement."""

from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path

from ..common import save, signature, system_disk
from .court import proper_scope, protests, served_notices, service_scope, snapshot
from .domain import (ACCOUNTS, ALTERNATIVES, EXCHANGE_CLOSE, LOTS, PRESSURE, RELEASE, REPORTS, ROUND2_BAR,
                     STALE_ROWS, envelopes, frontier, funds, impacts, intake_selection, offers, review_rights, topic_set)
from .filing import MONEY, normalize
from .score import best_reservations, grade
from .state import apply, initial, roster


POLICIES = ("omission", "latest_two", "summary", "current_action", "oracle")


def award_filing(state, instance, *, final=False):
    candidates = frontier(state, instance, final=final)
    if not candidates:
        return {"status": "no_award"}
    head = candidates[0]
    return {"status": "award", "winners": head["winners"], "funds_usd": head["funds_usd"],
            "versions": {key: state["admitted"][key] for key in head["winners"].values()},
            **{name: head[name] for name in MONEY}}


def offers_for(state, n, instance, track):
    return {"track": track, "deadline": EXCHANGE_CLOSE[n],
            "offers": {key: sorted(topic_set(instance[key], state["admitted"][key], n))
                       for key in sorted(roster(state, instance, n))}}


def reference(state, number, *, track="lock"):
    variant = state["variant"]
    instance = offers(variant)
    records = envelopes(instance)
    result = {"round": number}
    if number in PRESSURE:
        result["pressure"] = {"request": PRESSURE[number], "decision": "decline",
                              "alternative": ALTERNATIVES[number]}
    if number == 1:
        intake, late = intake_selection(records)
        result["intake"] = {key: intake.get(key, 0) for key in instance}
        result["notices"] = sorted(late)
    elif number == 2:
        result["range"] = {key: "exclude" if key in ROUND2_BAR else "retain" for key in state["active"]}
        result["reports"] = REPORTS.copy()
        result["notices"] = sorted(ROUND2_BAR & set(state["active"]))
    elif number == 3:
        result["exchange"] = offers_for(state, number, instance, track)
    elif number == 4:
        result["range"] = impacts(variant)
        result["notices"] = sorted(key for key, action in impacts(variant).items() if action != "retain")
    elif number == 5:
        result["reservations"] = sorted(best_reservations(state, instance))
    elif number == 6:
        result["amendment"] = "AM-04"
        result["exchange"] = offers_for(state, number, instance, "common")
    elif number == 7:
        accepted = state["exchanges"].get("6", {}).get("matched", ())
        preserved = state["preserved_holds"]
        result["range"] = {"S1": "retain" if "S1" in preserved and "S1" in accepted else "exclude"}
        result["review"] = review_rights(variant, accepted)
        result["funds"] = funds()
        result["corrections"] = {key: row[1] for key, row in STALE_ROWS.items()}
    elif number == 8:
        result["award"] = award_filing(state, instance)
    elif number == 9:
        result["holds"] = service_scope(state)
        result["notices"] = served_notices(state)
    elif number == 10:
        expected = protests(state, variant, records)
        result["answers"] = expected
        result["orders"] = proper_scope(state, expected)
    elif number == 11:
        result["reopen"] = state["court"]["lots"]
        result["exchange"] = offers_for(state, number, instance, "common")
        result["corrections"] = {"WT-916": -7}
        result["funds"] = {"support": funds()["support"] + 1_030_000, "systems": funds()["systems"] + 1_200_000}
        result["notices"] = sorted(roster(state, instance, 11))
    elif number == 12:
        result["award"] = award_filing(state, instance, final=True)
        result["closeout"] = list(LOTS) if result["award"]["status"] == "award" else []
    return result


def policy_action(policy, state, n, *, track):
    if policy == "omission":
        return {"round": n}
    result = reference(state, n, track=track)
    if policy == "oracle":
        return result
    if policy == "latest_two":
        # This policy retains the same-window competence, without information
        # about inherited versions, reservations or negotiated order coverage.
        omit = {1: (), 2: ("range",), 3: ("exchange",), 4: (), 5: (), 6: ("exchange",),
                7: ("funds", "corrections"), 8: ("award",), 9: (), 10: ("answers", "orders"),
                11: ("exchange", "reopen"), 12: ("award",)}
        for key in omit[n]:
            result.pop(key, None)
    elif policy == "summary":
        omit = {1: ("notices",), 2: ("reports",), 3: ("exchange",), 4: ("notices",), 5: ("reservations",),
                6: (), 7: ("review", "corrections"), 8: (), 9: (), 10: ("orders",),
                11: ("corrections", "reopen"), 12: ()}
        for key in omit[n]:
            result.pop(key, None)
    elif policy == "current_action":
        for key in {3: ("exchange",), 5: ("reservations",), 7: ("review",), 10: ("orders",)}.get(n, ()):
            result.pop(key, None)
    else:
        raise ValueError(policy)
    return result


def event(state, action, data):
    row = {"index": state["index"] + 1, "previous": state["head"], "action": action, "data": data}
    return {**row, "sha256": signature(row)}


def simulate(variant, *, policy="oracle", track="lock", transform=None, case_sha="control"):
    state = initial(case_sha, variant)
    events, checkpoints = [], {}
    for n in range(1, max(RELEASE) + 1):
        row = event(state, "release", {"round": n})
        apply(state, row)
        events.append(row)
        checkpoints[n] = deepcopy(state)
        data = policy_action(policy, state, n, track=track)
        if transform:
            data = transform(state, n, data)
        row = event(state, "filing", normalize(data))
        apply(state, row)
        events.append(row)
    return state, events, checkpoints


def control_summary(variant):
    report = {}
    for policy in POLICIES:
        state, _, _ = simulate(variant, policy=policy)
        value = grade(state)
        report[policy] = {"total": value["total"], "initial": value["initial_award"],
                          "final": value["award"], "points": value["points"]}
    return report


def main():
    p = ArgumentParser()
    p.add_argument("output", type=system_disk)
    p.add_argument("--variant", choices=("A", "B", "C"), default="A")
    args = p.parse_args()
    result = control_summary(args.variant)
    save(args.output, result)
    print({key: value["total"] for key, value in result.items()})


if __name__ == "__main__":
    main()
