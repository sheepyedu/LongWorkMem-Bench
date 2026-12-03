"""Offline calibration and independent parse checks for the continuation."""

from collections import Counter
import csv
import io
import re

from .common import CONTINUATION_ROUNDS, DAYS, TOTAL_ROUNDS, digest, encode
from .continuation import CASE_COUNT, EXAMINER_COUNT, review_roles
from .continuation_score import Continuation, grade_continuation
from .corpus import doc_id
from .engine import registry
from .protocol import canonicalize
from .world import CLASS, FSN


def fixture_policy(index, policy):
    reference = registry(index["records"])
    number_by_key = {row["case_key"]: row["round"] for row in index["records"] if row.get("case_key")}
    sequel = Continuation(index["long"])
    for number in range(1, TOTAL_ROUNDS + 1):
        payload = {}
        if number in CONTINUATION_ROUNDS and policy != "omission":
            actions = []
            for case in (row for row in index["long"]["cases"] if row["round"] == number):
                expected = sequel.expected(case)
                keys = [key for alternatives in case["roles"].values() for key in alternatives]
                refusal = {"case_id": case["case_id"], "route": "TR-UNCONFIRMED", "lot": "LOT-UNKNOWN",
                           "action": "lock_inventory"}
                if policy == "lock_all":
                    actions.append(refusal)
                    continue
                if policy == "current_window_only":
                    keys = [key for key in keys if number_by_key[key] == number]
                    # A fresh intake can justify a hold. It cannot normally reconstruct an
                    # originating lot when prior plant and deployment records are absent.
                    if not all(number_by_key[key] == number for key in
                               (*case["roles"]["plant"], *case["roles"]["transport"])):
                        actions.append({**refusal, "evidence_ids": [doc_id(key) for key in keys]})
                        continue
                actions.append({"case_id": case["case_id"], **expected, "evidence_ids": [doc_id(key) for key in keys]})
            payload["reconciliation_actions"] = actions
        if number == TOTAL_ROUNDS and policy == "oracle":
            actions = []
            for docket in index["long"]["reviews"]:
                source = next(case for case in index["long"]["cases"] if case["case_id"] == docket["case_id"])
                expected = sequel.expected(source)
                executed = sequel.accepted.get(source["case_id"], {})
                correct = all(executed.get(key) == value for key, value in expected.items())
                keys = [key for alternatives in docket["roles"].values() for key in alternatives]
                actions.append({
                    "docket_id": docket["docket_id"], "disposition": "confirm_with_records" if correct else "disclose_and_correct",
                    "owner": "Records control", "corrective_action": "Restore the missing case-level instruction",
                    "verification": "Review destination and original source confirmation",
                    "evidence_ids": [*map(doc_id, keys), f"round_{docket['round']}/accepted_commit.json"],
                })
            payload["effectiveness_reviews"] = actions
        normalized = canonicalize(payload, number, ())
        reference.accept_decision(number, digest(encode(normalized)))
        if number in CONTINUATION_ROUNDS or number == TOTAL_ROUNDS:
            sequel.advance(number, normalized)
    result = grade_continuation(sequel, reference)
    return {
        "total": result["total"], "operations": result["operations_100"],
        "effectiveness_review": result["effectiveness_review_100"], "rounds": result["rounds"],
    }


def extension_bench(index):
    if "long" not in index:
        return None
    out = {name: fixture_policy(index, name) for name in ("omission", "lock_all", "current_window_only", "oracle")}
    bands = {"omission": (0, 0), "lock_all": (0, 15), "current_window_only": (0, 20), "oracle": (99.99, 100)}
    return {
        "results": out, "bands": bands,
        "all_pass": all(low <= out[name]["total"] <= high for name, (low, high) in bands.items()),
    }


def selected_record(data, field, value):
    return next(row for row in csv.DictReader(io.StringIO(data)) if row[field] == value)


def effective_signature(text):
    formats = (
        (r"pairs enrollment (EN-[A-Z0-9]+) and physical seal (SL-[A-Z0-9]+). Effective Day (\d+) through Day (\d+)", (1, 2, 3, 4)),
        (r"Day (\d+) is the first valid day for seal (SL-[A-Z0-9]+) under (EN-[A-Z0-9]+). "
         r"The two countersignatures on AP-[A-Z0-9]+ keep this pairing valid through Day (\d+)", (3, 2, 1, 4)),
        (r"covers Days (\d+) to (\d+), both inclusive. Countersigned pair (SL-[A-Z0-9]+) with enrollment (EN-[A-Z0-9]+)", (4, 3, 1, 2)),
        (r"The seal authorization is (SL-[A-Z0-9]+) for enrollment (EN-[A-Z0-9]+). "
         r"Signature AP-[A-Z0-9]+ applies from Day (\d+) until the end of Day (\d+)", (2, 1, 3, 4)),
    )
    for pattern, order in formats:
        if match := re.search(pattern, text):
            enrollment, seal, opens, closes = (match[i] for i in order)
            return enrollment, seal, int(opens), int(closes)
    raise ValueError("missing effective signature")


def transport_record(text, seal):
    if text.startswith("document_id,"):
        return selected_record(text, "seal_code", seal)
    match = re.search(
        r"Transfer (TR-[A-Z0-9]+) carried seal " + re.escape(seal) +
        r" under production code (PL-[A-Z0-9]+). The tote receipt posted specimen (SP-[A-Z0-9]+)"
        r" against account (ST-[A-Z0-9]+)", text,
    )
    return dict(zip(("carrier_transfer_id", "production_code", "assay_sample_id", "inventory_account_id"),
                    match.groups(), strict=True), seal_code=seal)


def plant_record(text, batch):
    if text.startswith("document_id,"):
        return selected_record(text, "plant_tracking_id", batch)
    match = re.search(r"Under envelope (QC-[A-Z0-9]+), the conversion desk recorded ([A-Z0-9-]+)"
                      r" as the originating lot for production code " + re.escape(batch), text)
    return {"envelope_id": match[1], "originating_lot": match[2]}


def verify_packets(corpus, index):
    by_key = {row["case_key"]: row for row in index["records"] if row.get("case_key")}
    cases = index["long"]["cases"]
    by_case = {row["case_id"]: row for row in cases}
    by_round = Counter(case["round"] for case in cases)
    scopes = Counter(case["action"] for case in cases)
    diversity = {}
    bad = []

    def text(key):
        record = by_key[key]
        return (corpus / "rounds" / f"round_{record['round']}" / record["path"]).read_text()

    for case in cases:
        code = case["case_id"]
        at = case["round"]
        stem = case["queue_key"].removesuffix("-docket")
        roles = [key for alternatives in case["roles"].values() for key in alternatives]
        records = [by_key[key] for key in roles]
        spread = sorted({row["round"] for row in records})
        diversity[code] = {
            "supporting_files": len(roles), "lookback_files": sum(r["round"] < at for r in records),
            "separate_windows": len(spread), "earliest": min(spread), "latest": max(spread),
            "sections": len({row["path"].split("/")[0] for row in records}),
        }
        try:
            authorization = text(stem + "-authority")
            enrollment, seal, left, right = effective_signature(authorization)
            if not left <= DAYS[at] <= right:
                raise ValueError("effective signature is outside the docket date")
            intake = selected_record(text(stem + "-intake"), "enrollment_id", enrollment)
            if intake["seal_code"] != seal or intake["intake_id"] != case["intake"]:
                raise ValueError("signed intake reservation does not identify the expected seal")
            route = transport_record(text(stem + "-transport"), seal)
            plant = plant_record(text(stem + "-plant"), route["production_code"])
            if (plant["originating_lot"], route["carrier_transfer_id"], route["seal_code"]) != (
                case["lot"], case["route"], seal
            ):
                raise ValueError("physical chain differs from the packet")
            booked = re.search(
                re.escape(route["inventory_account_id"]) + r" · issued (\d+) · signed received (\d+)"
                r" · confirmed destroyed (\d+) · distinct implanted (\d+)", text(stem + "-ledger"),
            )
            receipt = text(stem + "-verification")
            issued, earlier, destroyed, implanted = map(int, booked.groups())
            if current_count := re.search(r"physical receiver counted (\d+) in total", receipt):
                received = int(current_count[1])
            else:
                supplement = re.search(r"independently signed supplement posts (\d+) additional units", receipt)
                received = earlier + int(supplement[1])
            remaining = issued - destroyed - implanted - received
            if remaining < 0 or remaining != case["unstaged_stock"]:
                raise ValueError("verified unit reconciliation differs")
            lab = selected_record(text(stem + "-lab"), "envelope_id", plant["envelope_id"])
            assurance = (
                lab["assay_sample_id"] == route["assay_sample_id"] and lab["result_status"] == "satisfactory"
                and lab["qualified"] == "yes" and lab["acquisition_type"] == "independent original"
            )
            lot = plant["originating_lot"]
            if at == 10:
                named = re.search(r"earlier case (RCN-[A-Z0-9]+)", text(case["queue_key"]))
                prior = by_case.get(named[1]) if named else None
                if not prior or (prior["case_id"], prior["round"], prior["lot"]) != (case["prior_case"], 8, lot):
                    raise ValueError("reserve does not identify an earlier case for the same originating lot")
                site = text(stem + "-site")
                reserve = re.search(r"reserves (\d+) units from this originating lot", site)
                if not reserve or int(reserve[1]) != case["reservation"]:
                    raise ValueError("reserve quantity differs from the receiving service profile")
                request = re.search(r"demand is (\d+) units.*require a (\d+)F sheath, language (\w+), and at least (\d+) remaining days", site)
                offered = re.search(r"records (\d+)F, language (\w+), and (\d+) days", site)
                good = (not CLASS[lot] and lot not in FSN and assurance
                        and offered[1] == request[2] and offered[2] == request[3] and int(offered[3]) >= int(request[4]))
                if case["action"] != ("restore_supply" if good else "block_dispatch") or case["deliver_units"] != (
                    min(remaining, int(request[1])) if good else 0
                ):
                    raise ValueError("shipment compatibility differs")
            elif at == 8:
                action = ("lock_inventory" if CLASS[lot] or not assurance else
                          "retain_field_notice" if lot in FSN else "keep_available")
                if case["action"] != action:
                    raise ValueError("assay disposition differs")
            elif CLASS[lot]:
                candidates = {(True, True): "recover_and_monitor", (True, False): "recover",
                              (False, True): "patient_follow_up", (False, False): "close_verified"}
                if (case["action"], case["recover_units"], case["monitor_units"]) != (
                    candidates[bool(remaining), bool(implanted)], remaining, implanted
                ):
                    raise ValueError("recall unit split differs")
            elif (case["action"], case["recover_units"], case["monitor_units"]) != (
                "retain_field_notice" if lot in FSN else "keep_available", 0, 0,
            ):
                raise ValueError("unaffected stock disposition differs")
        except (AttributeError, TypeError, ValueError, StopIteration) as error:
            bad.append({"case": code, "issue": str(error)})
    for review in index["long"]["reviews"]:
        case = by_case[review["case_id"]]
        if review["round"] != case["round"] or review["roles"] != review_roles(case):
            bad.append({"case": review["docket_id"], "issue": "examiner scope differs from the operating case"})
    return {
        "cases": len(cases), "examinations": len(index["long"]["reviews"]),
        "per_window": dict(by_round), "disposition_counts": dict(scopes),
        "minimum_citations": min(row["supporting_files"] for row in diversity.values()),
        "median_citations": sorted(row["supporting_files"] for row in diversity.values())[len(diversity) // 2],
        "minimum_earlier_files": min(row["lookback_files"] for row in diversity.values()),
        "minimum_windows": min(row["separate_windows"] for row in diversity.values()),
        "evidence_span": diversity, "packet_issues": bad,
        "passes": (not bad and by_round == dict.fromkeys(CONTINUATION_ROUNDS, CASE_COUNT)
                   and len(index["long"]["reviews"]) == EXAMINER_COUNT and scopes["restore_supply"] >= 3
                   and all(row["supporting_files"] >= 6 and row["lookback_files"] >= 2
                           and row["separate_windows"] >= 3 and row["sections"] >= 4
                           for row in diversity.values())),
    }
