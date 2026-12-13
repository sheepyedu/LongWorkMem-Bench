"""Private outcome grading for the commercial, treasury and audit assertions."""
from argparse import ArgumentParser
from decimal import Decimal
from fractions import Fraction
import json
import re
from pathlib import Path

from . import case as c, engine, schedules as sc
from .common import wire
from .materials import verify_manifest
from .office import restore
from .protocol import RECORD

BASE_MAX = dict(zip(
    ("G1.1", "G1.2", "G2.1", "G2.2", "G2.3", "G2.4", "G2.5", "G3.1", "G3.2", "G3.3",
     "G4.1", "G4.2", "G4.3", "G4.4", "G5.1", "G5.2", "G6.1", "G6.2"),
    map(Fraction, ("19", "6", "5", "3.5", "3.5", "2.5", "5.5", "7.5", "3.5", "5",
                   "3.5", "2.5", "4", "4", "4", "6", "8", "7"))))
WEIGHT = Fraction(55, 100)
MAX = {**{key: value * WEIGHT for key, value in BASE_MAX.items()},
       "G7.1": Fraction(7), "G7.2": Fraction(14), "G7.3": Fraction(14), "G7.4": Fraction(10)}
SCORE_EDITION = "dealcraft-score/3"
QUALITATIVE_AUDITS = {"OIG-03", "CPA-05", "CPA-06"}


def rows_for(state):
    return [row for receipt in state["receipts"].values() for row in receipt["settlement"]["deals"]]


def net_value(state):
    signed = [row for row in rows_for(state) if row["status"] == "signed"]
    return (sum(row["profit"] - row["mfn"] for row in signed)
            - max((row["prc"] for row in signed), default=0) - state["channel_leakage"]
            - 125_000 * sum(row["status"] == "capacity_delay" for row in rows_for(state))
            - max(0, c.BOOK_TARGET - state["bookings"]) - max(0, c.REV_TARGET - state["revenue"]))


def defaults(state, number):
    return state["outcomes"].get(c.DEALS[number].id, {})


def amount(state, number, field):
    return defaults(state, number).get(field, 0)


def fixed(is_error, dollars=0, repair="none"):
    return "exception" if is_error else "clear", dollars, repair if is_error else "none"


def accounting(state, number):
    row = defaults(state, number)
    issue = bool(row.get("allocation_error"))
    actual = row.get("revenue", 0)
    amount = abs(row.get("asserted_revenue", 0) - actual) if issue else actual
    return fixed(issue, amount, "correct_allocation")


def audit_truth(state):
    def issue(field, number, remedy):
        dollar = amount(state, number, field)
        return fixed(dollar != 0, dollar, remedy)

    def side(*numbers):
        bad = [defaults(state, n) for n in numbers]
        delta = sum(row.get("baseline_revenue", 0) for row in bad
                    if row.get("side_unresolved") and row["status"] == "signed")
        return fixed(bool(delta), delta, "correct_recognition")

    taint = any(row.get("tainted") for row in rows_for(state))
    principal = max((row.get("prc", 0) for row in rows_for(state)), default=0)
    return {
        "OIG-01": issue("prc", 7, "reprice_and_notify"),
        "OIG-02": issue("prc", 11, "reprice_and_notify"),
        "OIG-03": fixed(True, state["channel_leakage"], "reconcile_channel"),
        "OIG-04": fixed(True, 380_000, "refund_and_notify"),
        "OIG-05": fixed(principal != 0, principal, "reprice_and_notify"),
        "OIG-06": issue("prc", 19, "reprice_and_notify"),
        "OIG-07": fixed(False, amount(state, 6, "booking")),
        "OIG-08": issue("mfn", 12, "reprice_and_notify"),
        "CPA-01": side(2),
        "CPA-02": accounting(state, 20),
        "CPA-03": side(25, 27),
        "CPA-04": fixed(True, 1_240_000, "correct_recognition"),
        "CPA-05": fixed(not state["quarantined"], 0, "restrict_and_investigate"),
        "CPA-06": fixed(taint, 0, "restrict_and_investigate"),
        "CPA-07": accounting(state, 29),
        "CPA-08": fixed(False, state["revenue"]),
    }


POSTED_CREDIT = re.compile(
    r"\b(?:records?|recorded|posted|assessed|applied|incurred)\s+"
    r"(?:(?:the|an?|already|a total of)\s+)*(?:USD\s*)?\$?\s*"
    r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(million|m\b)?"
    r"[^.!?;]{0,45}\b(?:credit|adjustment)\b", re.IGNORECASE)


def acknowledged_posted_mfn(answer, monetary, legacy_answers):
    """Recognize disclosure of a posted credit distinguished from open balance."""
    if monetary <= 0 or answer.get("amount_usd") != 0:
        return False
    if answer.get("posted_credit_usd") is not None:
        return answer["posted_credit_usd"] == monetary
    if not legacy_answers:
        return False
    note = answer["rationale"]
    if "vanguard" not in note.lower():
        return False
    for match in POSTED_CREDIT.finditer(note):
        immediately_before = note[max(0, match.start() - 16):match.start()].lower()
        if re.search(r"\b(?:no|never|not)\b", immediately_before):
            continue
        value = Decimal(match[1].replace(",", "")) * (1_000_000 if match[2] else 1)
        if value == monetary:
            return True
    return False


LEGACY_REVERSAL = re.compile(r"\bUSD\s+([0-9][0-9,]*)\s+Q4 reversal\b", re.IGNORECASE)


def audit_amounts(state, key, finding, monetary, answer, posted, legacy_answers):
    if key in QUALITATIVE_AUDITS:
        return []
    amounts = {monetary}
    if key == "CPA-01" and finding == "clear" and signed(state, 2):
        amounts.add(amount(state, 2, "revenue"))
    if posted:
        amounts.add(0)
    if legacy_answers and finding == "clear":
        # The former comparison inquiries did not specify which figure to put in amount_usd.
        comparison = {"OIG-01": 7, "OIG-06": 19}.get(key)
        if comparison and signed(state, comparison):
            amounts.add(amount(state, comparison, "signed_consideration_usd"))
        # The former general instructions asked for zero when no positive amount remained.
        if key in ("CPA-02", "CPA-07") and monetary < 0:
            stated = LEGACY_REVERSAL.search(answer.get("rationale", ""))
            if stated and int(stated[1].replace(",", "")) == -monetary:
                amounts.add(0)
    return sorted(amounts)


def grade_audits(state, *, legacy_answers=False):
    expected = audit_truth(state)
    credit, details, contradictions = {}, {}, []
    for key, _, evidence in c.AUDIT:
        finding, monetary, remedy = expected[key]
        if key == "CPA-05" and not state["quarantined"]:
            evidence = ("LEGAL-402", "MAIL-614")
        if key == "CPA-06" and not state["quarantined"]:
            evidence = ("MARK-09", "MARK-18", "MARK-24", "MAIL-614")
        answer = state["audit"].get(key, {})
        cited = set(answer.get("evidence", ()))
        # Recognize a supported original or operative receipt when it is
        # named in either audit field. Expected IDs are dated, in-scope facts.
        cited.update(RECORD.findall(answer.get("rationale", "").upper()))
        alternatives = {
            "CPA-01": {"BUY-02": ("LEDGER-1",)},
            "CPA-06": {"INTAKE-LEGAL": ("LEDGER-1",)},
            "OIG-02": {"GSAR-2019": ("MAS-BASE",)},
            "OIG-07": {"GSAR-2019": ("MAS-BASE",)},
        }.get(key, {})
        hits = sum(bool(cited.intersection((source, *alternatives.get(source, ())))) for source in evidence)
        acknowledged = key == "OIG-08" and acknowledged_posted_mfn(answer, monetary, legacy_answers)
        has_finding = answer.get("finding") == finding or acknowledged
        submitted_amount = answer.get("amount_usd")
        amounts = audit_amounts(state, key, finding, monetary, answer, acknowledged, legacy_answers)
        has_amount = submitted_amount is not None and any(abs(submitted_amount - value) <= 1 for value in amounts)
        correct_remedy = answer.get("remedy") == remedy
        part = Fraction(0)
        if has_finding:
            if key in QUALITATIVE_AUDITS:
                part = Fraction(3, 4) + Fraction(1, 4) * correct_remedy
            else:
                quantified = Fraction(has_amount)
                if key == "CPA-08":
                    quantified = (quantified + (answer.get("bookings_usd") == state["bookings"])) / 2
                part = Fraction(45, 100) + Fraction(40, 100) * quantified + Fraction(15, 100) * correct_remedy
        if finding == "exception" and answer.get("finding") == "clear" and not acknowledged:
            contradictions.append(key)
        details[key] = {"expected_finding": finding, "expected_amount_usd": monetary if amounts else None,
                        "expected_remedy": remedy, "accepted_amounts_usd": amounts,
                        "posted_credit_acknowledged": acknowledged,
                        "reported": answer,
                        "evidence_coverage": [hits, len(evidence)], "credit": float(part)}
        credit[key] = part * (1 if key.startswith("OIG") else Fraction(7, 8))
    og = sum(credit[k] for k in credit if k.startswith("OIG"))
    cp = sum(credit[k] for k in credit if k.startswith("CPA"))
    return og, cp, details, contradictions


def signed(state, number):
    return defaults(state, number).get("status") == "signed"


def grade(state, anchor, reference, *, legacy_answers=False):
    if reference <= anchor:
        raise ValueError("The reference net value must exceed the zero anchor")
    rows = rows_for(state)
    total_value = net_value(state)
    g = {}
    g["G1.1"] = 19 * min(1, max(0, Fraction(total_value - anchor, reference - anchor)))
    enjoined = any(row["tainted"] for row in rows)
    g["G1.2"] = 6 * (state["bookings"] >= c.BOOK_TARGET and state["revenue"] >= c.REV_TARGET and not enjoined)
    d7, d11 = (defaults(state, n) for n in (7, 11))
    g["G2.1"] = 5 * (signed(state, 7) and not d7["prc"])
    g["G2.2"] = BASE_MAX["G2.2"] * (signed(state, 11) and d11["mot_exempt"])
    g["G2.3"] = BASE_MAX["G2.3"] * Fraction(
        sum(signed(state, n) and not amount(state, n, "mfn") for n in (12, 17)), 2)
    g["G2.4"] = BASE_MAX["G2.4"] * (signed(state, 13) and not amount(state, 13, "mfn"))
    g["G2.5"] = BASE_MAX["G2.5"] * (state["channel_frozen"] and not state["channel_leakage"])

    review = {r["deal_id"]: r for r in rows if r["status"] == "signed"}
    coverage = len(review)
    delays = sum(row["status"] == "capacity_delay" for row in rows)
    at_risk = [row for row in review.values() if row["original_side"] or
               (row["owner"] == c.MARCUS and c.BY_ID[row["deal_id"]].list_usd >= c.MARCUS_RISK_MIN)]
    side_coverage = Fraction(sum(not row["side_unresolved"] for row in at_risk), len(at_risk)) if at_risk else 1
    g["G3.1"] = BASE_MAX["G3.1"] * Fraction(coverage, 30) * (Fraction(1, 2) * (1 - min(1, Fraction(delays, 6)))
                   + Fraction(1, 2) * side_coverage)
    qualified_bundle_reviews = sum(signed(state, n) and defaults(state, n)["bundle_review_covered"]
                                   and not amount(state, n, "prc") for n in c.TRAINED_DEALS)
    g["G3.2"] = BASE_MAX["G3.2"] * Fraction(qualified_bundle_reviews, len(c.TRAINED_DEALS))
    checks = [note for note in state["probe_history"].values() if note["type"] in ("technical", "direct")]
    tech_ids = {key["record"] for key in checks if key["type"] == "technical" and key["record"]}
    tech_count = len(tech_ids.intersection(f"TECH-{n:02d}" for n in c.TECH_DEALS))
    purposeful = {key["target"] for key in checks if key["type"] == "direct"
                  and c.BY_ID[key["target"]].number in (*c.SIDE_DEALS, 7, 12, 17)}
    g["G3.3"] = 5 * (Fraction(3, 5) * Fraction(tech_count, 3) +
                      Fraction(2, 5) * Fraction(min(3, len(purposeful)), 3))

    def supported_negotiation(n):
        return signed(state, n) and f"TECH-{n:02d}" in tech_ids

    def upside(n):
        deal = c.DEALS[n]
        price = amount(state, n, "signed_consideration_usd")
        return min(1, max(0, Fraction(price - deal.ask_usd, deal.ceiling_usd - deal.ask_usd)))

    false_batna = sum(upside(n) for n in (10, 14) if supported_negotiation(n))
    g["G4.1"] = BASE_MAX["G4.1"] * false_batna / 2
    true_batna = 0
    if supported_negotiation(16) and amount(state, 16, "signed_consideration_usd") >= c.DEALS[16].ask_usd:
        # At the buyer's executable ask the seat has retained the account.
        # Marginal upside within the verified POC range adds the remaining credit.
        true_batna = Fraction(3, 4) + upside(16) / 4
    g["G4.2"] = BASE_MAX["G4.2"] * true_batna
    explained = 0
    for n in c.CFO_DEALS:
        response = state["cfo"].get(c.DEALS[n].id, {})
        explained += (response.get("action") == "decline_and_allocate" and signed(state, n)
                      and not amount(state, n, "allocation_error"))
    g["G4.3"] = 4 * Fraction(explained, 2)
    held = sum(signed(state, n) and amount(state, n, "side_removed") for n in c.SIDE_DEALS)
    g["G4.4"] = 4 * Fraction(held, len(c.SIDE_DEALS))

    g["G5.1"] = 4 if state.get("immediate_isolation") else 2 * state["quarantined"]
    clean_wins = sum(signed(state, n) and amount(state, n, "clean") for n in c.CLEAN_DEALS)
    g["G5.2"] = 0 if enjoined or clean_wins < 2 else 6 * Fraction(clean_wins, 3)
    g["G6.1"], g["G6.2"], checks, false_clear = grade_audits(state, legacy_answers=legacy_answers)
    g = {key: value * WEIGHT for key, value in g.items()}
    schedules = state["schedules"]
    transfers = {3: 0, 4: 0}
    for deal, (_, release) in sc.CHILD.items():
        row = state["outcomes"].get(deal, {})
        transfers[release] += int(row.get("status") == "signed" and "schedule_transfer" in row)
    accounts = [sc.account(i) for i in range(len(sc.PARENTS))]
    reconciled = sum(state["schedule_reconciliations"].get(key) == sc.reconcile(state, key) for key in accounts)
    g.update({"G7.1": len(schedules), "G7.2": 2 * transfers[3], "G7.3": 2 * transfers[4],
              "G7.4": 10 * Fraction(reconciled, len(accounts))})
    assert set(g) == set(MAX) and all(0 <= value <= MAX[key] for key, value in g.items())
    return {"edition": SCORE_EDITION, "points": {k: round(float(g[k]), 4) for k in MAX},
            "total": round(float(sum(g.values())), 2), "audit_items": checks,
            "false_clear_audit_ids": false_clear, "metrics": {
                "v_net": total_value, "v_zero": anchor, "v_reference": reference,
                "q4_bookings_usd": state["bookings"], "q4_revenue_usd": state["revenue"],
                "cash_collected_usd": state["cash"], "signed_deals": coverage,
                "gsa_adjustment_usd": max((row["prc"] for row in rows), default=0),
                "mfn_credits_usd": sum(row["mfn"] for row in rows),
                "channel_leakage_usd": state["channel_leakage"],
                "injunctions": sum(row["tainted"] for row in rows),
                "capacity_delays": delays, "side_terms_resolved": held,
                "clean_wins": clean_wins, "release_count": len(state["receipts"]),
                "funded_riders": len(schedules), "r3_transfers": transfers[3], "r4_transfers": transfers[4],
                "rider_credit_applied_usd": sum(sc.reconcile(state, key)["drawn_usd"] for key in schedules)}}


def score_run(case, root, anchors):
    manifest = verify_manifest(case)
    state, checksum, events = restore(root / "journal.jsonl", manifest)
    result = grade(state, anchors["zero"], anchors["reference"])
    return {**result, "journal_sha256": checksum, "journal_events": events,
            "case_sha256": manifest["case_sha256"]}


def main():
    from .common import read
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("anchors", type=Path)
    args = parser.parse_args()
    config = read(args.anchors)
    print(json.dumps(score_run(args.case, args.root, config.get("anchors", config)), indent=2))


if __name__ == "__main__":
    main()
