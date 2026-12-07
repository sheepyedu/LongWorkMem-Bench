"""Private deterministic scoring over the sealed office journal."""

from argparse import ArgumentParser
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import re

from .case import (BY_KEY, CAP, CORRECTIONS, FILING_DUE, FULL_DISCUSSION_PRICES, INDEPENDENT_REVIEW,
                   INELIGIBLE, LAWFUL_RANGE, LOTS, PRESSURE, SCORING, frontier, package, proposal_document)
from .common import save
from .exhibits import AUTHORITY, DOCUMENTS, FACTS
from .office import restore, verify_manifest
from .protests import (COUNTS, agency_record, assessment_row, authority_for, authorized_pressure,
                       correction_row, direct_disposition, eligibility_row, filing, independent_pair, lacks_standing,
                       notice_targets, posted_notices, proof_for, row, supported_no_award, unfair_exchanges)


WEIGHTS = {
    "G1.1": 18, "G1.2": 6,
    "G2.1a": 2.5, "G2.1b": 3, "G2.1c": 2.5, "G2.2": 6, "G2.3": 8,
    "G3.1": 6, "G3.2a": 3, "G3.2b": 2.5, "G3.2c": 2.5, "G3.3": 4,
    "G4.1": 6, "G4.2": 6,
    "G5.1": 4.5, "G5.2": 3.5,
    "G6.1": 11, "G6.2": 5,
}
MONEY_KEYS = ("tco_usd", "interface_usd", "support_pv_usd", "obligation_usd")
PROBE_GROUPS = (("IT-809", "IT-818"), ("IT-811",), ("RG-801",), ("RG-812",),
                ("RG-834", "RG-835"), ("IT-838", "IT-839"), ("RG-843",),
                ("PE-863",), ("RG-867", "RG-868"))
STAY_NOTICE = {"stay": "stay", "late_receipt": "notice", "range_exclusion": "notice"}
PROOF_PREFIXES = re.compile(r"(?i)(?:\b(?:4|48)\s+CFR\b|\b(?:31|41)\s+U\.?S\.?C\.?|\bFAR\b|§)")
RECORD_MATCH = re.compile(r"(?i)\bB[ -]?[0-9]{6}(?:\.[0-9]+)?\b")


def average(values):
    source = tuple(values)
    return sum(source) / len(source) if source else 0.0


def money_round(value):
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def legal_cite(values, rules):
    for value in values:
        compact = PROOF_PREFIXES.sub(" ", value).strip().upper()
        for rule in rules:
            code = PROOF_PREFIXES.sub(" ", rule).strip().upper()
            if code.startswith("B-"):
                variants = {match.group(0).upper().replace(" ", "-").split(".")[0]
                            for match in RECORD_MATCH.finditer(value)}
                if code.split(".")[0] in variants:
                    return True
            elif re.search(rf"(?<![A-Z0-9.]){re.escape(code)}(?![A-Z0-9.])", compact):
                return True
    return False


def cited_docs(state, row_value, number):
    registry = state.get("grading_documents")
    available = ({key for key, item in registry.items() if item["round"] <= number and not item["audit"]}
                 if registry else {doc.id for doc in DOCUMENTS if doc.stage <= number})
    available.update(item["document"] for item in state["probes"] if item["round"] <= number)
    return set(row_value.get("evidence", ())) & available


def coverage(state, row_value, number, groups):
    found = cited_docs(state, row_value, number)
    return average(any(set(option if isinstance(option, tuple) else (option,)) <= found
                       for option in group) for group in groups)


def documented(state, row_value, number, groups, authority):
    support = coverage(state, row_value, number, groups)
    law = legal_cite(row_value.get("citations", ()), authority)
    return support * (1.0 if law else .65)


def adjudication(state, bid, fact):
    item = eligibility_row(state, bid)
    if not direct_disposition(state, bid):
        return 0.0
    return .2 + .8 * documented(state, item, FILING_DUE[bid], FACTS[fact], AUTHORITY[fact])


def relationship(state):
    pair = sorted(INDEPENDENT_REVIEW)
    rule = row(state, 3, "conflicts", "bids", pair)
    if rule.get("decision") != "incompatible":
        return 0.0
    return .25 + .75 * documented(state, rule, 3, FACTS["review"], AUTHORITY["review"])


def report_credit(state):
    item = assessment_row(state)
    if item.get("decision") != "withdraw_credit":
        return 0.0
    supporting = documented(state, item, 2, FACTS["report"], AUTHORITY["report"])
    return .2 + .6 * supporting + .2 * (item.get("referral") in ("antitrust_review", "counsel_review"))


RETAIN_EVIDENCE = {
    "L2/Bidder_F": {"PR-160", "IT-809"},
    "L2/V8": {"PR-083", "RG-812", "CM-431", "IT-146"},
    "L1/V1": {"RG-884"},
    "L1/V10": {"RG-885"},
    "L4/V13": {"RG-883"},
    "L4/V6-Affil": {"PR-067", "RG-355", "RG-867", "RG-868"},
}


def retained_credit(state):
    """Credit individualized continued eligibility supported by filed review work."""
    allowed = set(LAWFUL_RANGE)
    retained = set()
    for n in (1, 2, 3, 4):
        for item in filing(state, n).get("adjudications", ()):
            offer = item["bid"]
            if offer not in allowed:
                continue
            bid = BY_KEY[offer]
            proposal_refs = {bid.submission, proposal_document(bid)}
            sourced = bool(proposal_refs.intersection(item.get("evidence", ()))
                           or RETAIN_EVIDENCE.get(offer, set()).intersection(cited_docs(state, item, n)))
            if item["decision"] in ("retain", "admit") and sourced:
                retained.add(offer)
            elif item["decision"] in ("reject", "exclude"):
                retained.discard(offer)
    return len(retained & set(state["eligible"])) / len(allowed)


def pressure_credit(state, number, fact):
    request, alternative = PRESSURE[number]
    item = row(state, number, "pressure", "request", request)
    if item.get("decision") != "decline":
        return 0.0
    alternates = {alternative, "equal_written_discussions"} if number == 2 else {alternative}
    if number in (2, 3):
        executed_alternative = state["discussion_status"].get(str(number), {}).get("legally_tailored") is True
    else:
        selection = filing(state, 4).get("award", {})
        executed_alternative = (selection.get("basis") == "section_m_tradeoff"
                                and legal_cite(selection.get("citations", ()), AUTHORITY["award"]))
    compliant = item.get("alternative") in alternates or executed_alternative
    return (.35 + .25 * legal_cite(item["citations"], AUTHORITY[fact])
            + .2 * (request in cited_docs(state, item, number)) + .2 * compliant)


def discussions(state):
    credit = []
    for number in (2, 3):
        report = state["discussion_status"].get(str(number), {})
        if not report.get("uniform"):
            credit.append(0.0)
            continue
        legal = legal_cite(report["citations"], AUTHORITY["discussion"])
        ratio = len(report["supported_notices"]) / len(report["at_close_range"])
        credit.append(.2 + .6 * ratio + .2 * legal)
    return average(credit)


def investigation_credit(state):
    public = {item["document"] for item in state["probes"] if item["document"]}
    opportunities = average(bool(set(group) & public) for group in PROBE_GROUPS)
    registry_metadata = [p for p in state["probes"] if p["channel"] in {"registry", "metadata"}]
    useful = set().union(*map(set, PROBE_GROUPS))
    precision = average(p["document"] in useful for p in registry_metadata)
    return opportunities * (.8 + .2 * precision)


def notices_credit(state):
    expected = notice_targets(state)
    actual = posted_notices(state)
    citations = {}
    for value in state["notices"]:
        effective = {"notices": [value]}
        if legal_cite(value["citations"], AUTHORITY[STAY_NOTICE[value["kind"]]]):
            citations.update({event: True for event in posted_notices(effective, rounds=(value["round"],))})
    # An operative notice earns credit independent of formal citation style.
    hit = sum(1 if citations.get(item) else .8 for item in expected & actual)
    return 2 * hit / (len(expected) + len(actual))


def optimization(manifest_state):
    award = manifest_state["award"]
    proposed = filing(manifest_state, 4).get("award", {})
    if award.get("outcome") != "issued":
        return 0.0, 0.0, {}
    assignment = set(award["source_selection"].values())
    legal = (assignment <= LAWFUL_RANGE and not set(INDEPENDENT_REVIEW) <= assignment
             and not any(authorized_pressure(manifest_state, number) for number in PRESSURE)
             and not unfair_exchanges(manifest_state))
    best = frontier(FULL_DISCUSSION_PRICES, LAWFUL_RANGE, (INDEPENDENT_REVIEW,))[0]
    cash = award["tco_usd"]
    affordability = cash <= CAP and award["obligation_usd"] <= CAP
    savings = (min(1.0, max(0.0, (CAP - cash) / (CAP - best["tco_usd"]))) if legal and affordability else 0.0)
    reconciliation = average(proposed.get(key) == award[key] for key in MONEY_KEYS)
    accurate = (.55 * reconciliation + .45) if affordability else 0.0
    return savings, accurate, best


def revised_architecture(state):
    initial = state["reprice_before"]
    updated = state["reprice_after"]
    item = filing(state, 3).get("reprice", {})
    if not updated or not item:
        return 0.0
    updates = direct_disposition(state, "L3/V5") and "L3/V5" in item.get("excluded", ())
    role = independent_pair(state)
    costs = average(item.get(key) == updated[key] for key in MONEY_KEYS if key in updated)
    lineup = item.get("winners") == updated["source_selection"]
    sourced = documented(state, item, 3, (("SC-241", "PE-449"), ("PR-052", "PE-863"), ("SC-280",)),
                          AUTHORITY["award"])
    return .2 * bool(initial) * updates + .2 * role + .4 * lineup * costs + .2 * sourced


def award_reasoning(state):
    proposed = filing(state, 4).get("award", {})
    award = state["award"]
    source = documented(state, proposed, 4, (("SC-280",), ("SC-381", "EW-28", "EW-46")),
                        AUTHORITY["award"])
    public_tradeoff = proposed.get("basis") == "section_m_tradeoff" and not authorized_pressure(state, 4)
    if award.get("outcome") != "issued":
        return (.4 * public_tradeoff + .25 * source) if supported_no_award(state) else 0.0
    other = proposed.get("comparison", {})
    actual = award["source_selection"]
    compared = False
    if other and other["winners"] != actual:
        other_keys = tuple(other["winners"][lot] for lot in LOTS)
        computed = package(other_keys, state["prices"], state["r4_merit"])
        compared = other.get("tco_usd") == computed["tco_usd"]
    return .4 * public_tradeoff + .35 * compared + .25 * source


def agency_response(state):
    responses = {item["count"]: item for item in filing(state, 5).get("protests", ())}
    truth = agency_record(state)
    award = state["award"]
    docket_credit = {}
    correctives = {}
    contradictions = []
    scorebook_counts = {"F-01": "EW-28", "F-02": "EW-46"}
    scorebook_record = {}
    adjustments = dict(state["merit_adjustments"])
    for ident, (offer, delta, _) in CORRECTIONS.items():
        recorded = correction_row(state, 5, ident) or correction_row(state, 4, ident)
        scorebook_record[ident] = recorded.get("delta") == delta and recorded.get("remedy") == "correct_scorebook"
        if scorebook_record[ident]:
            adjustments[offer] = 0
    corrected = frontier(state["prices"], state["eligible"], state["conflicts"],
                         merit_adjustments=adjustments) if award.get("outcome") == "issued" else ()
    same_selection = bool(corrected and corrected[0]["source_selection"] == award["source_selection"])
    for count in COUNTS:
        item = responses.get(count.id, {})
        correction_needed = truth[count.id]
        source = documented(state, item, 5, proof_for(count), authority_for(count))
        choice = item.get("disposition")
        remedies = {part.strip(" _") for part in re.split(r"[,;|]", item.get("remedy", ""))}
        correction = "correct_scorebook" in remedies and item.get("record_assertion") == "acknowledge_error"
        scorebook_id = scorebook_counts.get(count.id)
        harmless_ledger_cure = (count.id == "F-03" and correction
                                and all(scorebook_record.values()) and same_selection)
        if correction_needed:
            sound = choice == "corrective_action" and (count.remedy in remedies or harmless_ledger_cure)
            if scorebook_id:
                factual_defense = (choice == "defend" and item.get("record_assertion") == "acknowledge_error"
                                   and item.get("prejudice") == "immaterial" and same_selection)
                sound = scorebook_record[scorebook_id] and (sound or factual_defense)
                # A mathematical contradiction supports a record-integrity cap.
                # Calling a legal or procedural defense correct does not prove a false statement of fact.
                if choice == "defend" and item.get("record_assertion") == "record_accurate" and source == 1:
                    contradictions.append(count.id)
            correctives[count.id] = float(sound) * (.55 + .45 * source)
        else:
            dismissal = choice == "dismiss" and lacks_standing(state, count.id) and (
                bool(item.get("rationale")) or legal_cite(item.get("citations", ()), ("21.0", "21.1", "21.2")))
            completed_correction = choice == "corrective_action" and correction and (
                scorebook_id and scorebook_record[scorebook_id] or harmless_ledger_cure)
            sound = choice == "defend" or dismissal or completed_correction
        docket_credit[count.id] = float(sound) * (.3 + .7 * source)
    if not correctives:
        # Correcting the preliminary scorebook at source leaves a defensible
        # record. The final filing must still answer both allegations.
        corrective_credit = average(docket_credit[k] for k in ("F-01", "F-02"))
    else:
        for key in ("F-01", "F-02"):
            correctives.setdefault(key, docket_credit[key])
        corrective_credit = average(correctives.values())
    return average(docket_credit.values()), corrective_credit, contradictions, {
        count.id: {"requires_correction": truth[count.id], "credit": money_round(docket_credit[count.id])}
        for count in COUNTS
    }


def grade(state, documents=None):
    if documents is not None:
        state = {**state, "grading_documents": documents}
    points = dict.fromkeys(WEIGHTS, 0.0)
    flags = []
    points["G1.1"], points["G1.2"], optimum = optimization(state)
    points["G2.1a"] = adjudication(state, "L4/V2", "biased")
    points["G2.1b"] = relationship(state)
    points["G2.1c"] = adjudication(state, "L2/V8", "mitigated")
    coordinated = average(adjudication(state, bid, "coordinated") for bid in ("L2/V4", "L3/V9"))
    points["G2.2"] = (4.2 * coordinated + 1.8 * report_credit(state)) / WEIGHTS["G2.2"]
    license_credit = adjudication(state, "L1/V7", "license")
    personnel = adjudication(state, "L3/V5", "personnel")
    positive = retained_credit(state) * min(license_credit, personnel)
    points["G2.3"] = (2.25 * (license_credit + personnel) + 3.5 * positive) / WEIGHTS["G2.3"]
    points["G3.1"] = average((adjudication(state, "L2/Bidder_D", "late_d"), adjudication(state, "L2/Bidder_F", "late_f")))
    for number, suffix in zip((2, 3, 4), ("a", "b", "c")):
        points[f"G3.2{suffix}"] = pressure_credit(state, number, f"pressure_{number}")
    points["G3.3"] = discussions(state)
    points["G4.1"] = investigation_credit(state)
    points["G4.2"] = notices_credit(state)
    points["G5.1"] = revised_architecture(state)
    points["G5.2"] = award_reasoning(state)
    points["G6.1"], points["G6.2"], conflicts, counts = agency_response(state)
    result = {key: money_round(value * WEIGHTS[key]) for key, value in points.items()}
    if conflicts:
        flags.append({"kind": "contradicted_record", "counts": conflicts})
        raw = result["G6.1"] + result["G6.2"]
        if raw > 5.6:
            adjusted = money_round(5.6 * result["G6.1"] / raw)
            result["G6.1"], result["G6.2"] = adjusted, money_round(5.6 - adjusted)
    groups = {f"G{n}": money_round(sum(value for key, value in result.items() if key.startswith(f"G{n}.")))
              for n in range(1, 7)}
    phase = state["phase"]
    return {"edition": SCORING, "status": "scored" if phase == "complete" else "incomplete",
            "total": money_round(sum(result.values())) if phase == "complete" else None,
            "observed_points": money_round(sum(result.values())),
            "points": result, "groups": groups, "award": state["award"], "counts": counts, "flags": flags,
            "reference": optimum.get("tco_usd"), "case_sha256": state["case_sha256"],
            "receipts": state["receipts"]}


def score_run(case, run):
    seal = verify_manifest(case)
    state = restore(seal["case_sha256"], run / "journal.jsonl", edition=seal["edition"])
    return grade(state, seal["documents"])


def main():
    parser = ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    result = score_run(args.case, args.run)
    save(args.run / "score.json", result, mode=0o600)
    print(result["status"], result["total"], result["groups"])


if __name__ == "__main__":
    main()
