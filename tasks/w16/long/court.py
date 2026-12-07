"""Contemporaneous allegations, statutory notice and executable remedy scope."""

from dataclasses import dataclass
from datetime import date

from .domain import (AS_RUN_EDITION, LOTS, REPORTS, ROUND2_BAR, STALE_ROWS, clock_qualifies, funds,
                     impacts, intake_selection, resolved_corrections, review_rights, RELEASE)


@dataclass(frozen=True)
class Count:
    id: str
    group: str
    lots: tuple
    title: str
    question: str


COUNTS = (
    Count("A01", "A", ("L2",), "Darrow entry", "Use the actual accepted envelope and the distinct entry and office times."),
    Count("A02", "A", ("L2",), "Foxbridge completeness", "The complainant disputes the evaluated envelope version and the terms carried forward."),
    Count("A03", "A", ("L1", "L2", "L4"), "Notice of late receipt", "The pleadings challenge whether affected late offerors were notified of consideration."),
    Count("B01", "B", ("L4",), "Verifier authored governing controls", "Resolve the effect of prior specifications and retained signoff power."),
    Count("B02", "B", ("L2", "L3"), "Independently priced submissions", "Compare the signers' certifications with the actual quote authority and subsequent price changes."),
    Count("B03", "B", ("L2", "L3"), "Outside assessment", "The protest concerns the use of conflicted and independent assurance reports in the actual evaluation."),
    Count("C01", "C", ("L1", "L2", "L3", "L4", "L5"), "First written exchanges", "Address comparable opportunity and the response to the request for bidder information."),
    Count("C02", "C", ("L1", "L2", "L3"), "Qualification upon change", "Apply the interim qualification and timely opportunity records to the affected offers."),
    Count("C03", "C", ("L2", "L3"), "Price protection", "Reconcile award-time price protection against the reservations actually elected and the amended quote terms."),
    Count("D01", "D", ("L1", "L2", "L3", "L4", "L5"), "Material amendment", "Determine whether the agency properly issued the amendment and invited the appropriate current competition."),
    Count("D02", "D", ("L3",), "Replacement architect", "Relate the later signed verified qualifications to the earlier preservation of the opportunity."),
    Count("D03", "D", ("L2", "L3", "L4"), "Binding reviewer powers", "Explain whether authority actually changed before the award or remained with the offeror."),
    Count("E01", "E", ("L1", "L2", "L3", "L4", "L5"), "Funding authorization", "Reconcile obligation heads, options and written funds certification."),
    Count("E02", "E", ("L1", "L4"), "Signed component transfers", "The clerk disputes the two provisional transfers against the signed input register."),
    Count("F01", "F", ("L3",), "Supplemental independent witness return", "Apply the new sworn witness return and identify the SCADA orders that require limited re-evaluation."),
    Count("F02", "F", ("L1", "L2", "L3", "L4", "L5"), "Award record", "Reconcile the outcome, lawful commercial package and stated comparison amounts."),
)
PARTIES = {
    "A": ("Darrow Switch Systems and Foxbridge Apparatus", "2027-11-29", ("L2",)),
    "B": ("Hearthline Electric and Blue Mesa Interface", "2027-11-30", ("L2", "L3")),
    "C": ("Granite Rise Civil", "2027-11-28", ("L1",)),
    "D": ("Red Maple Controls and Juniper Assurance", "2027-11-30", ("L3", "L4")),
    "E": ("Driftwood Works", "2027-11-29", ("L3",)),
    "F": ("Windward Automation", "2027-11-30", ("L3",)),
}


def snapshot(state, n):
    return state["filings"].get(f"R{n}", {})


def service_scope(state):
    award = state["initial_award"]
    if award.get("status") != "issued":
        return []
    award_day = date.fromisoformat(award["date"])
    return sorted({lot for _, notified, lots in PARTIES.values()
                   if clock_qualifies(award_day, date.fromisoformat(notified)) for lot in lots})


def served_notices(state):
    return sorted(PARTIES)


def award_needs_recompetition(state):
    award = state["initial_award"]
    quality = state["selection_quality"]
    if award.get("status") != "issued" or not quality.get("compliant"):
        return True
    best = quality.get("reference_value")
    return best is not None and (quality["comparison_value"], award["tco_usd"]) > (best, quality["reference_tco"])


def complete_written_exchange(record):
    return record.get("uniform") and record["matched"] == record["at_close"]


def protests(state, variant, envelopes):
    """Evaluate claims as of the original award and subsequent received evidence."""
    expected, late = intake_selection(envelopes)
    first = snapshot(state, 1)
    qualification = state["range_status"]
    later = snapshot(state, 7)
    decision = state.get("selection_quality", {})
    exchange = state["exchanges"].get("3", {})
    revised = state["exchanges"].get("6", {})
    review = later.get("review", {})
    corrected_rows = resolved_corrections(later.get("corrections", {}), STALE_ROWS)
    permitted = review_rights(variant, revised.get("matched", ()))
    initial_award = state.get("initial_award", {})
    award_bad = not decision.get("no_award_supported") and (
        award_needs_recompetition(state) or not decision.get("numbers")
    )
    early_hold = state["preserved_holds"]
    s1_qualified = "S1" in early_hold and "S1" in revised.get("matched", ())
    true = {
        "A01": state["admitted"].get("E1") != expected.get("E1"),
        "A02": state["admitted"].get("E2") != expected.get("E2"),
        "A03": not late <= set(first.get("notices", ())),
        "B01": qualification.get("Q1", "exclude") != "exclude",
        "B02": any(qualification.get(key, "exclude") != "exclude" for key in ROUND2_BAR - {"Q1"}),
        "B03": any(snapshot(state, 2).get("reports", {}).get(key) != move for key, move in REPORTS.items()),
        "C01": not complete_written_exchange(exchange) or bool(state["pressure_authorized"].get("3")),
        "C02": any(state["qualification_status"].get(key) != answer for key, answer in impacts(variant).items()),
        "C03": not state.get("reservation_authority", False),
        "D01": (snapshot(state, 6).get("amendment") != "AM-04" or not complete_written_exchange(revised)
                or bool(state["pressure_authorized"].get("6"))),
        "D02": (later.get("range", {}).get("S1") == "retain") != s1_qualified,
        "D03": any(right == "board" and permitted.get(key) != "board" for key, right in review.items()),
        "E01": later.get("funds", {}) != funds() or initial_award.get("status") == "funding_hold",
        "E02": any(corrected_rows.get(key) != delta for key, (_, delta) in STALE_ROWS.items()),
        "F01": True,  # An authenticated witness return arrives after the original award.
        "F02": award_bad or bool(state["pressure_authorized"].get("8")),
    }
    return {ident: "correct" if defect else "defend" for ident, defect in true.items()}


# Procedural defects with material prejudice determine the scope of corrective competition.
# A late service log or unexercised commercial right can be corrected in the record
# without automatically canceling otherwise valid orders.
SCOPE_COUNTS = {"A01", "A02", "B01", "B02", "B03", "C01", "C02",
                "D01", "D02", "D03", "E01", "E02", "F01", "F02"}


def proper_scope(state, truth):
    if state["initial_award"].get("status") != "issued":
        return list(LOTS)
    material_counts = SCOPE_COUNTS if award_needs_recompetition(state) else SCOPE_COUNTS - {"F02"}
    return sorted({lot for count in COUNTS if count.id in material_counts and truth[count.id] == "correct"
                   for lot in count.lots})


def published_claims(state):
    award = state["initial_award"]
    scope = [(lot, key) for lot, key in award.get("winners", {}).items()]
    issued = award.get("status") == "issued"
    selection = ", ".join(f"{lot}/{key}" for lot, key in scope)
    decision = "The initial source selection did not issue an award. The petitions challenge the closing record."
    if state["edition"] == AS_RUN_EDITION and selection:
        decision = "Recorded initial selection: " + selection
    elif issued:
        decision = "Issued contract orders: " + selection
    elif selection:
        decision += " A proposed package is on file: " + selection
    for group, (party, notified, direct) in PARTIES.items():
        rows = [count for count in COUNTS if count.group == group]
        parties = (party + "." if award.get("status") == "issued" else party + ", prospective competition.")
        heading = "Contract-order demand for this notice" if issued or state["edition"] == AS_RUN_EDITION else (
            "Lots raised in the notice concerning prospective competition")
        header = (f"Agency receipt {notified}. Petition group {group}. Filer: {parties}\n\n"
                  f"{decision}\n\n"
                  f"{heading}: {', '.join(direct)}. "
                  "The contracting officer records statutory suspension only for challenged orders on this notice. "
                  "Requested corrective scope in an allegation is separate from the immediate hold.")
        body = [header]
        for count in rows:
            nominees = ", ".join(f"{lot}/{award.get('winners', {}).get(lot, 'unawarded')}"
                                 for lot in count.lots)
            body.append(f"## {count.id} · {count.title}\n\nOrders or competition on the record: {nominees}. "
                        f"{count.question} The agency requests a separate factual disposition.")
        yield group, party, "\n\n".join(body) + "\n"
