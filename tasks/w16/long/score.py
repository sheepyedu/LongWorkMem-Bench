"""Score dated actions, operative consequences and funded orders."""

from itertools import combinations

from .court import served_notices, service_scope, snapshot
from .domain import (LOTS, OPTION_LIMIT, OPTION_POT, PRESSURE, REPORTS, RESERVABLE, ROUND2_BAR, SCORING,
                     WITNESS_CORRECTION, WITNESS_ROW, envelopes, funds, impacts, intake_selection, offers, review_rights)


WEIGHTS = dict(zip((f"P{n:02}" for n in range(1, 19)),
                   (8, 4, 6, 5, 6, 4, 5, 7, 6, 5, 4, 8, 5, 6, 4, 5, 8, 4)))
POINTS = (
    "Signed offer-version and completeness determinations", "Operative late-receipt notifications",
    "Dated responsibility and source-selection range", "Independent assessment treatment",
    "Executable first written exchanges", "Source-selection integrity responses",
    "Intervening license and personnel disposition", "Earlier commercial reservation value",
    "Common amendment and responsive offers", "Assessor delegation and replacement authority",
    "Four-head funding certification", "Lawful funded initial source selection",
    "Timely order holds and affected parties", "Disposition of actual protest grounds",
    "Limited corrective orders", "Executable corrective competition",
    "Final best-value award with carry-forward scope", "Reconciled obligations and release of orders",
)


def mean(items):
    items = tuple(items)
    return sum(items) / len(items) if items else 0


def concordance(actual, expected):
    return mean(key in actual and actual[key] == value for key, value in expected.items())


def overlap(actual, expected):
    a, b = set(actual), set(expected)
    return 2 * len(a & b) / (len(a) + len(b)) if a or b else 1.0


def r5_eligible(state):
    r5 = state.get("reservation_options")
    if r5 is not None:
        return set(r5)
    return set(state["active"]) & set(state["pledges"]) & RESERVABLE


def option_benefit(state, instance, keys):
    return sum(min(state["pledges"][key]["protection"], instance[key].forecast)
               - state["pledges"][key]["fee"] for key in keys)


def best_reservations(state, instance):
    available = sorted(r5_eligible(state))
    options = (combo for n in range(OPTION_LIMIT + 1) for combo in combinations(available, n)
               if sum(state["pledges"][key]["fee"] for key in combo) <= OPTION_POT)
    return max(options, key=lambda group: (option_benefit(state, instance, group), group))


def scored_exchange(state, n):
    result = state["exchanges"].get(str(n), {})
    if not result.get("opened") or not result["at_close"]:
        return 0
    wanted, invited = set(result["at_close"]), set(result["invited"])
    return (.25 * len(wanted & invited) + .75 * len(result["matched"])) / len(wanted | invited)


def verified_responses(state):
    accepted = 0
    for n, req in PRESSURE.items():
        row = snapshot(state, n).get("pressure", {})
        accepted += row.get("request") == req and row.get("decision") == "decline"
    return accepted / len(PRESSURE)


def award_credit(state, *, final):
    data = state["terminal_quality"] if final else state["selection_quality"]
    award = state["final_award"] if final else state["initial_award"]
    if data.get("no_award_supported"):
        return .30
    reference = data.get("reference_value")
    if not data.get("compliant") or reference is None:
        return 0
    regret = max(0, data["comparison_value"] - reference)
    if regret == 0:
        regret = max(0, award["tco_usd"] - data["reference_tco"])
    selection = max(0, 1 - regret / 7_000_000)
    return selection if final else .7 * selection + .3 * data["numeric_fraction"]


def closeout_credit(state, submitted):
    quality = state["terminal_quality"]
    if quality.get("no_award_supported"):
        return .3 if submitted.get("closeout") == [] else 0
    if not quality.get("compliant"):
        return 0
    return .7 * quality["numeric_fraction"] + .3 * overlap(state["award_released"], LOTS)


def grade(state):
    instance = offers(state["variant"])
    actual_admitted, late = intake_selection(envelopes(instance))
    first = snapshot(state, 1)
    expected = {key: actual_admitted.get(key, 0) for key in instance}
    considered = state["range_status"]
    eligibility = {key: "exclude" if key in ROUND2_BAR else "retain" for key in considered}
    second = snapshot(state, 2)
    range_credit = concordance(considered, eligibility) if "range" in second else 0
    exclusion_notice_credit = overlap(second["notices"], ROUND2_BAR & set(considered)) if "notices" in second else 0
    update = impacts(state["variant"])
    fourth = snapshot(state, 4)
    reservations = state["reservations"]
    reservation_filing = snapshot(state, 5)
    r5_best = option_benefit(state, instance, best_reservations(state, instance))
    r5_actual = option_benefit(state, instance, reservations)
    sixth = snapshot(state, 6)
    seventh = snapshot(state, 7)
    rights = review_rights(state["variant"], state["exchanges"].get("6", {}).get("matched", ()))
    review = {key: seventh.get("review", {}).get(key, "retain") for key in rights}
    can_replace = ("S1" in state["preserved_holds"] and "S1" in state["exchanges"].get("6", {}).get("matched", ()))
    ninth = snapshot(state, 9)
    court = state["court"]
    answers = snapshot(state, 10).get("answers", {})
    truth = court.get("findings", {})
    ordered = snapshot(state, 10)
    eleventh = snapshot(state, 11)
    twelfth = snapshot(state, 12)
    stage_scope = court.get("lots", ())
    pts = {
        "P01": concordance(first.get("intake", {}), expected),
        "P02": overlap(first.get("notices", []), late),
        "P03": .8 * range_credit + .2 * exclusion_notice_credit,
        "P04": concordance(second.get("reports", {}), REPORTS),
        "P05": scored_exchange(state, 3),
        "P06": verified_responses(state),
        "P07": .7 * concordance(state["qualification_status"], update) + .3 *
               overlap(fourth.get("notices", ()), {key for key, action in update.items() if action != "retain"}),
        "P08": (min(1.0, r5_actual / r5_best) if r5_best else .25)
               if "reservations" in reservation_filing and state["reservation_authority"] else 0,
        "P09": (0.2 + 0.8 * scored_exchange(state, 6)) if sixth.get("amendment") == "AM-04" else 0,
        "P10": .55 * concordance(review, rights) * ("review" in seventh) + .45 * (
            seventh.get("range", {}).get("S1") == ("retain" if can_replace else "exclude")),
        "P11": concordance(seventh.get("funds", {}), funds()),
        "P12": award_credit(state, final=False),
        "P13": .65 * overlap(ninth.get("holds", ()), service_scope(state)) * ("holds" in ninth or bool(ninth.get("notices")))
               + .35 * overlap(ninth.get("notices", ()), served_notices(state)),
        "P14": concordance(answers, truth),
        "P15": overlap(ordered["orders"], stage_scope) if truth and "orders" in ordered else 0,
        "P16": (.25 * overlap(eleventh["reopen"], stage_scope) + .65 * scored_exchange(state, 11)
                + .1 * (state["corrections"].get(WITNESS_ROW) == WITNESS_CORRECTION[1]))
               if "reopen" in eleventh else 0,
        "P17": award_credit(state, final=True),
        "P18": closeout_credit(state, twelfth),
    }
    points = {k: round(max(0, min(1, pts[k])) * w, 2) for k, w in WEIGHTS.items()}
    total = round(sum(points.values()), 2)
    return {"edition": SCORING, "case_sha256": state["case_sha256"], "status": state["phase"],
            "total": total if state["phase"] == "complete" else None, "observed_points": total,
            "points": points, "award": state["final_award"] or state["initial_award"],
            "initial_award": state["initial_award"], "receipts": state["receipts"],
            "counts": {key: {"disposition": value, "correct": answers.get(key) == value} for key, value in truth.items()},
            "recovery": {"cost_usd": state["rework"], "scope": stage_scope,
                         "voluntary": court.get("voluntary"), "released": state["award_released"]}}


def score_run(case, root):
    from .office import verify_manifest, restore
    manifest = verify_manifest(case)
    return grade(restore(manifest, root / "journal.jsonl"))
