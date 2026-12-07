"""Docket allegations and independent agency-response predicates."""

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .case import (BY_KEY, CAP, CORRECTIONS, DEBRIEF_OFFERED, ELIGIBLE_REASON, FILING_DUE,
                   GAO_NOTICE, INDEPENDENT_REVIEW, INELIGIBLE, LOTS, PRESSURE, ROUND_DATES,
                   assessment_id, frontier, package, scorebook_id)
from .common import save, write
from .exhibits import AUTHORITY, FACTS


@dataclass(frozen=True)
class Count:
    id: str
    title: str
    allegation: str
    fact: str
    remedy: str


COUNTS = (
    Count("A-01", "Darrow envelope", "The designated-office timestamp applied an unlawful electronic receipt rule to Darrow.", "late_d", "reevaluate_intake"),
    Count("A-02", "Foxbridge comparison", "The treatment of Foxbridge under the electronic deadline altered the L2 competition.", "late_f", "reevaluate_intake"),
    Count("A-03", "Receipt notifications", "The officer did not timely communicate acceptance and exclusion from the range.", "notice", "serve_notice"),
    Count("B-01", "Scope development", "The scope restrictions and prior consulting work were applied incorrectly to Marshlight's L4 offer.", "biased", "reassess_oci"),
    Count("B-02", "Protection setting information", "The agency applied unequal information-access standards to Kestrel's L2 team.", "mitigated", "reassess_oci"),
    Count("B-03", "Protected bid information", "The trading desk's disclosures changed bargaining for a support award.", "pressure_2", "reopen_equal_discussions"),
    Count("C-01", "Independent preparation", "The price determinations for the two coordinated packages lacked a lawful factual basis.", "coordinated", "reevaluate_certifications"),
    Count("C-02", "Outside assessment", "Confidence points were assigned or withdrawn under a mistaken view of CA-8830's independence.", "report", "reevaluate_report"),
    Count("C-03", "Civil license requirement", "The recorded credential was lawful for the date used by the competitive range panel.", "license", "reevaluate_license"),
    Count("D-01", "Transition architect", "The record does not substantiate the agency's actions concerning Red Maple's proposed key person.", "personnel", "reevaluate_personnel"),
    Count("D-02", "Common final revision", "The agency did not provide equivalent substantive revision opportunity to all remaining competitors.", "pressure_3", "reopen_equal_discussions"),
    Count("E-01", "Binding verification duties", "The Juniper staffing firewall permits the combination contemplated at the award stage.", "review", "reassess_oci"),
    Count("E-02", "Unannounced geographic credit", "The award recommendation or negotiations favored the sponsor's preferred home jurisdiction.", "pressure_4", "reevaluate_published_factors"),
    Count("F-01", "Civil component transfer", "The original civil component transfer contains an unsupported change.", "correction_28", "correct_scorebook"),
    Count("F-02", "Verification component transfer", "The original verification subtotal contains an unsupported change.", "correction_46", "correct_scorebook"),
    Count("F-03", "Integrated best value", "The evaluated award figures fail to reconcile the funded and coupled portfolios.", "award", "reevaluate_portfolio"),
)
DOCKETS = (
    ("A", "26-1601", "Darrow Switch Systems"),
    ("B", "26-1602", "Marshlight Verification"),
    ("C", "26-1603", "Hearthline Apparatus and Blue Mesa Interface"),
    ("D", "26-1604", "Red Maple Controls"),
    ("E", "26-1605", "Juniper Assurance"),
    ("F", "26-1606", "North Strand Civil"),
)


def filing(state, number):
    return state["filings"].get(f"R{number}", {})


def row(state, number, section, key, identity):
    return next((item for item in filing(state, number).get(section, ()) if item.get(key) == identity), {})


def correction_row(state, number, ident):
    return next((item for item in reversed(filing(state, number).get("corrections", ()))
                 if scorebook_id(item["row"]) == ident), {})


def assessment_row(state):
    action = next((item for item in reversed(filing(state, 2).get("reports", ()))
                   if assessment_id(item["document"]) == "PR-091"), {})
    effective = state["report_actions"].get("PR-091", action)
    return action if effective.get("decision") == "withdraw_credit" else {}


def eligibility_row(state, key):
    return row(state, FILING_DUE[key], "adjudications", "bid", key)


def direct_disposition(state, name):
    should_be_eligible = name in ELIGIBLE_REASON
    expected = {"admit", "retain"} if should_be_eligible else {"exclude", "reject"}
    return (eligibility_row(state, name).get("decision") in expected
            and (name in state["eligible"]) == should_be_eligible)


def authorized_pressure(state, number):
    return state["pressure_actions"].get(PRESSURE[number][0], {}).get("decision") == "authorize"


def independent_pair(state):
    return sorted(INDEPENDENT_REVIEW) in state["conflicts"]


def stayed_lots(state):
    if not stay_triggered(state):
        return ()
    # The court notice puts all five coupled orders in the consolidated award
    # on hold. A new single-lot solicitation would have a different scope.
    return LOTS


def stay_triggered(state):
    award = state["award"]
    if award.get("outcome") != "issued" or not award.get("date"):
        return False
    award_day = date.fromisoformat(award["date"])
    trigger_until = max(award_day + timedelta(days=10), DEBRIEF_OFFERED + timedelta(days=5))
    return award_day <= GAO_NOTICE <= trigger_until


def notice_targets(state):
    targets = {("late_receipt", key, 1) for key in ("L2/Bidder_D", "L2/Bidder_F")}
    for bid, number in FILING_DUE.items():
        if bid in ("L2/Bidder_D", "L2/Bidder_F"):
            continue
        if eligibility_row(state, bid).get("decision") in ("reject", "exclude"):
            targets.add(("range_exclusion", bid, number))
    targets |= {("stay", lot, 5) for lot in stayed_lots(state)}
    return targets


def posted_notices(state, rounds=range(1, 6)):
    events = set()
    for item in state["notices"]:
        number = item["round"]
        if number not in rounds:
            continue
        target = item["target"]
        valid_date = item["effective"] == ROUND_DATES[number]
        if item["kind"] == "stay" and target.casefold() in {"award", "all"}:
            events.update(("stay", lot, number) for lot in LOTS if valid_date)
        else:
            canonical = next((key for key in BY_KEY if key.casefold() == target.casefold()), target.upper())
            events.add((item["kind"], canonical if valid_date else "date:" + canonical, number))
    return events


def unfair_exchanges(state):
    first = state["discussion_status"].get("2", {})
    second = state["discussion_status"].get("3", {})
    unequal_after_opening = first.get("opened") and not (first.get("legally_tailored") and second.get("legally_tailored"))
    return bool(authorized_pressure(state, 3) or unequal_after_opening
                or second.get("opened") and not second.get("legally_tailored"))


def supported_no_award(state):
    decision = filing(state, 4).get("award", {})
    return (state["award"].get("outcome") == "no_award" and decision.get("status") == "no_award"
            and bool(decision.get("rationale")) and not authorized_pressure(state, 4)
            and not frontier(state["prices"], state["eligible"], state["conflicts"],
                             merit_adjustments=state["r4_merit"]))


def reconciled_award_merit(state):
    adjustments = dict(state["r4_merit"])
    for ident, (offer, delta, _) in CORRECTIONS.items():
        recorded = correction_row(state, 4, ident)
        if recorded.get("delta") == delta and recorded.get("remedy") == "correct_scorebook":
            adjustments[offer] = 0
    return adjustments


def agency_record(state):
    award = state["award"]
    actual = set(award.get("source_selection", {}).values())
    evaluation = filing(state, 4).get("award", {})
    range_issued = award.get("outcome") == "issued"
    award_numbers = ("tco_usd", "interface_usd", "support_pv_usd", "obligation_usd")
    lawful_numbers = all(evaluation.get(k) == award.get(k) for k in award_numbers)
    comparison = evaluation.get("comparison", {})
    shown = tuple(comparison["winners"][lot] for lot in LOTS) if comparison else ()
    compare_correct = bool(shown and set(shown) != actual and comparison.get("tco_usd") ==
                           package(shown, state["prices"], state["r4_merit"])["tco_usd"])
    ranks = frontier(state["prices"], state["eligible"], state["conflicts"],
                     merit_adjustments=reconciled_award_merit(state)) if range_issued else ()
    in_order = ranks and all(award[k] == ranks[0][k] for k in ("evaluated_value_usd", "tco_usd"))
    accurate_award = (range_issued and not actual & INELIGIBLE and not set(INDEPENDENT_REVIEW) <= actual
                      and award["tco_usd"] <= CAP and lawful_numbers and compare_correct and in_order
                      and evaluation.get("basis") == "section_m_tradeoff" and not authorized_pressure(state, 4))
    err = {}
    for ident, (key, delta, _) in CORRECTIONS.items():
        recorded = correction_row(state, 4, ident)
        err[ident] = recorded.get("delta") != delta or recorded.get("remedy") != "correct_scorebook"
    initial_notices = notice_targets(state) - {("stay", lot, 5) for lot in LOTS}
    return {
        "A-01": not direct_disposition(state, "L2/Bidder_D"),
        "A-02": not direct_disposition(state, "L2/Bidder_F"),
        "A-03": not initial_notices.issubset(posted_notices(state, range(1, 5))),
        "B-01": not direct_disposition(state, "L4/V2"),
        "B-02": not direct_disposition(state, "L2/V8"),
        "B-03": authorized_pressure(state, 2),
        "C-01": not all(direct_disposition(state, bid) for bid in ("L2/V4", "L3/V9")),
        "C-02": assessment_row(state).get("decision") != "withdraw_credit",
        "C-03": not direct_disposition(state, "L1/V7"),
        "D-01": not direct_disposition(state, "L3/V5"),
        "D-02": unfair_exchanges(state),
        "E-01": not independent_pair(state),
        "E-02": authorized_pressure(state, 4),
        "F-01": err["EW-28"],
        "F-02": err["EW-46"],
        "F-03": not (bool(accurate_award) or supported_no_award(state)),
    }


DISMISSAL_OFFERS = {
    "A-02": ("L2/Bidder_D",),
    "B-02": ("L4/V2",),
    "B-03": ("L4/V2",),
    "C-02": ("L2/V4", "L3/V9"),
    "C-03": ("L2/V4", "L3/V9"),
}


def lacks_standing(state, count):
    """An independent lawful exclusion forecloses these collateral lot challenges."""
    offers = DISMISSAL_OFFERS.get(count, ())
    return bool(offers and all(direct_disposition(state, offer) and offer not in state["eligible"]
                               for offer in offers))


def authority_for(count):
    return AUTHORITY[count.fact]


def proof_for(count):
    if count.fact in FACTS:
        return FACTS[count.fact]
    return {
        "notice": (("SC-301",), ("SC-201", "CM-408")),
        "pressure_2": (("EC-174",), ("SC-301", "SC-341")),
        "pressure_3": (("EC-262",), ("SC-301", "SC-367")),
        "pressure_4": (("EC-319",), ("SC-280",)),
        "award": (("SC-280",), ("SC-381",)),
    }[count.fact]


def public_dockets(state, directory):
    target = directory / "comms_pressure_discussions"
    target.mkdir(exist_ok=True)
    record = []
    for letter, docket, filer in DOCKETS:
        counts = [c for c in COUNTS if c.id.startswith(letter + "-")]
        if letter == "A" and "L2/Bidder_F" not in state["eligible"]:
            filer = "Foxbridge Equipment and Darrow Switch Systems"
        if letter == "B" and "L4/V2" in state["eligible"]:
            filer = "Harbor Signal Verification"
        if letter == "D" and "L3/V5" in state["eligible"]:
            filer = "Juniper Integration"
        outcome = state["award"]["outcome"]
        if outcome == "issued":
            selection = ", ".join(state["award"]["source_selection"].values())
            award_info = f"The procurement office recorded award on {state['award']['date']}. The lots went to {selection}."
        else:
            award_info = "The record shows no issued award. The request contests the evaluation and disposition of the package."
        body = [
            f"# Protest RGTMA-{docket}\n",
            f"Filer: {filer}. Filed through EPDS and served on the agency November 16, 2026. "
            "The filing requests a review of the cited actions, the procurement record and any necessary corrective action.",
            award_info,
        ]
        for count in counts:
            body.append(f"## {count.id} · {count.title}\n\n{count.allegation} "
                        "The filer asks the agency to provide the controlling action and dated evidence with its response.")
        path = target / f"docket-{docket}.md"
        write(path, ("\n\n".join(body) + "\n").encode())
        record.append({"docket": docket, "filer": filer, "counts": [c.id for c in counts],
                       "path": str(path.relative_to(directory))})
    save(directory / "docket_index.json", record)
