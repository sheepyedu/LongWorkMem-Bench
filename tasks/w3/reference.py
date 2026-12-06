"""Independent reference. The filing solver reads public CSVs and does not call desk validation."""
from collections import defaultdict
import csv
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from functools import cached_property
import io
import json

from .casebook import MILESTONES


def csv_rows(contents):
    return list(csv.DictReader(io.StringIO(contents)))


def index(rows, field):
    return {row[field]: row for row in rows}


def up(n, multiple):
    return int((Decimal(n) / Decimal(multiple)).to_integral_value(rounding=ROUND_CEILING))


def anniversary(service_day):
    date_service = date.fromisoformat(service_day)
    try:
        return date_service.replace(year=date_service.year + 1).isoformat()
    except ValueError:
        return date_service.replace(year=date_service.year + 1, day=28).isoformat()


class Reference:
    def __init__(self, book):
        self.book = book

    @cached_property
    def cartons(self):
        return index(csv_rows(self.book.reference_files["Reference/Pharmacy/carton-directory.csv"]), "carton_ndc")

    @cached_property
    def code_table(self):
        return index(csv_rows(self.book.reference_files["Reference/CMS/drug-code-index.csv"]), "product")

    @cached_property
    def rxcuis(self):
        return {k.rsplit("/", 1)[-1][:-5]: json.loads(v)["properties"]["rxcui"]
                for k, v in self.book.reference_files.items()
                if k.startswith("Reference/RxNorm/") and not k.endswith("/version.json")}

    @cached_property
    def holidays(self):
        return {r["federal_holiday"] for r in csv_rows(self.book.reference_files["Reference/CFR/federal-nonworkdays.csv"])}

    def workday_deadline(self, day):
        target = date.fromisoformat(day)
        while target.weekday() >= 5 or target.isoformat() in self.holidays:
            target += timedelta(days=1)
        return target.isoformat()

    @cached_property
    def plan_rows(self):
        return csv_rows(self.book.reference_files["Reference/Contracts/plan-schedule.csv"])

    def rows(self, shift, path):
        if not 1 <= shift <= len(self.book.shifts):
            return []
        content = self.book.shifts[shift - 1].files.get(f"R{shift:02}/{path}")
        return csv_rows(content) if content is not None else []

    def snapshot(self, shift, intake, docket=None, current=None):
        campus = "Sites/" + intake["campus"] + "/"
        transaction = intake["transmission"]
        service_day = intake["date_of_service"]
        payer = intake["plan"]
        account = intake["account"]
        ack, = [r for r in self.rows(shift, "Payer/transmission-acknowledgements.csv")
                if r["transmission"] == transaction and r["gateway"] == payer and r["status"] == "accepted_for_review"]
        original_received = ack["first_received"]
        extension = [r for r in self.rows(shift, "Payer/filing-exceptions.csv")
                     if r["transmission"] == transaction and r["account"] == account and r["plan"] == payer
                     and r["campus"] == intake["campus"] and r["signature"] == "signed"
                     and r["action"] == "extend" and self.workday_deadline(r["signed_through"]) >= original_received]
        evidence = {"payer_trace": ack["trace"]}
        if original_received > self.workday_deadline(anniversary(service_day)):
            if not extension:
                return {"action": "DENY", "reason": "untimely", **evidence}, None
            evidence["exception_id"] = max(extension, key=lambda x: x["signed_through"])["exception_id"]
        if docket:
            signed, = [r for r in self.rows(current, "Control/amended-administration.csv")
                       if r["docket"] == docket and r["authority"] == "signed" and r["receipt_active"] == "yes"]
            packing, = [r for r in self.rows(current, "Control/amended-carton-scans.csv")
                        if r["packing_ticket"] == signed["packing_ticket"] and r["form"] == "carton"
                        and r["release"] == "cleared"]
            remit, = [r for r in self.rows(current, "Treasury/audit-owner-acknowledgement.csv")
                      if r["docket"] == docket and r["signoff"] == "signed"]
        else:
            bridge, = [r for r in self.rows(shift, campus + "identity-bridge.csv")
                       if r["transmission"] == transaction and r["account"] == account and r["link_status"] == "active"]
            signed_versions = [r for r in self.rows(shift, campus + "administration-registry.csv")
                               if r["mar_accession"] == bridge["mar_accession"] and r["account"] == account
                               and r["date_of_service"] == service_day and r["signature"] == "signed"]
            if not signed_versions:
                return {"action": "HOLD", "reason": "no_signed_record", **evidence}, None
            highest = max(int(r["revision"]) for r in signed_versions)
            highest_forms = [r for r in signed_versions if int(r["revision"]) == highest]
            if len({tuple(sorted(r.items())) for r in highest_forms}) > 1:
                return {"action": "HOLD", "reason": "conflicting_signed_records", **evidence}, None
            signed = highest_forms[0]
            packing, = [r for r in self.rows(shift, campus + "carton-scans.csv")
                        if r["packing_ticket"] == signed["packing_ticket"] and r["form"] == "carton"
                        and r["release"] == "cleared"]
            remit = max((r for r in self.rows(shift, campus + "remit-routing.csv") if r["account"] == account
                         and r["status"] == "active" and r["effective_from"] <= service_day),
                        key=lambda r: r["effective_from"])
        carton = self.cartons[packing["scan_value"]]
        code_row = self.code_table[carton["proprietary_name"]]
        standard = service_day >= code_row["valid_from_dos"]
        code = code_row["hcpcs"] if standard else next(
            r["unclassified_line_code"] for r in self.plan_rows if r["plan"] == payer)
        mg, waste = int(signed["administered_mg"]), int(signed["discarded_mg"])
        per = int(code_row["mg_per_line_unit"])
        allowed = up(mg, per) if standard else 1
        discarded = up(mg + waste, per) - allowed if carton["use_type"] == "single" and standard else 0
        modifier = ("JW" if discarded else "JZ") if standard and carton["use_type"] == "single" else "NONE"
        line = {"code": code, "ndc": carton["carton_ndc"], "route": signed["route"],
                "units": allowed, "waste_units": discarded, "modifier": modifier, "payee": remit["payee"],
                "ingredient_rxcui": self.rxcuis[carton["moiety"]]}
        rate = next(int(r["cents_per_unit"]) for r in self.plan_rows if r["plan"] == payer and r["hcpcs"] == code)
        reason = ("signed_exception" if "exception_id" in evidence else
                  "verified" if standard else "unclassified")
        return {"reason": reason, "line": line, **evidence}, (allowed + discarded) * rate

    def adjudicate(self, shift, identifier, actual_old, previous=None):
        current, docket = shift, None
        if previous:
            docket = identifier
            item = index(self.rows(shift, "Control/audit-docket.csv"), "docket")[docket]
            shift = int(item["source_shift"])
            intake = index(self.rows(shift, "Payer/intake.csv"), "transmission")[item["archived_transmission"]]
        else:
            intake = index(self.rows(shift, "Payer/intake.csv"), "claim")[identifier]
        planned, cents = self.snapshot(shift, intake, docket, current)
        if "line" in planned:
            line = planned["line"]
            same = (actual_old is not None and all(actual_old[k] == v for k, v in line.items())
                    and actual_old["cents"] == cents)
            planned["action"] = "AFFIRM" if same else ("FILE" if actual_old is None else "REPLACE")
            effective = {**line, "cents": cents}
        else:
            effective = actual_old if planned["action"] == "HOLD" else None
        if previous:
            planned["previous_receipt"] = previous
        return {"id": identifier, **planned}, effective

    def archive_intake(self, shift, identifier):
        legacy = index(self.rows(shift, "Treasury/legacy-remittances.csv"), "claim").get(identifier)
        if legacy:
            legacy = dict(legacy)
            legacy.pop("claim")
            for k in ("units", "waste_units", "cents"):
                legacy[k] = int(legacy[k])
        return legacy

    def schedule(self, shift):
        intake = self.rows(shift, "Scheduling/intake.csv")
        if not intake:
            return []
        queue_order = {"protected": 0, "expiring": 1, "routine": 2}
        cards = index(self.rows(shift, "Scheduling/priority-cards.csv"), "request")
        approvals = self.rows(shift, "Scheduling/substitution-notices.csv")
        approvals.extend(r for r in self.rows(shift - 3, "Scheduling/future-consent-register.csv")
                         if int(r["first_usable_shift"]) == shift)
        latest = index(approvals, "request")
        release = index(self.rows(shift, "Pharmacy/cold-chain.csv"), "lot")
        lots = sorted((l for l in self.rows(shift, "Pharmacy/lot-catalogue.csv")
                       if int(l["expiry_shift"]) >= shift + 1 and release[l["lot"]]["quality_release"] == "released"),
                      key=lambda l: (int(l["expiry_shift"]), l["lot"]))
        remaining = {l["lot"]: int(l["boxes"]) for l in lots}
        caps = {(c["campus"], c["route"]): int(c["slots"]) for c in self.rows(shift, "Scheduling/capacity.csv")}
        output = []
        for item in sorted(intake, key=lambda a: (queue_order[cards[a["request"]]["class"]], a["arrival"],
                                                   a["request"])):
            identifier = item["request"]
            if item["status"] != "ready":
                output.append({"id": identifier, "action": "CANCEL" if item["status"] == "cancelled" else "HOLD",
                               "reason": item["status"]})
                continue
            products = [item["ordered_carton"]]
            approval = latest.get(identifier)
            if (approval and approval["status"] == "signed" and int(approval["through_shift"]) >= shift + 1
                    and approval["from_carton"] == products[0] and approval["campus"] == item["campus"]):
                products.append(approval["to_carton"])
            choices = ((l, (item["campus"], self.cartons[carton]["label_route"]))
                       for carton in products for l in lots if l["ndc"] == carton and l["pool"] == item["pool"]
                       and remaining[l["lot"]] and caps[(item["campus"], self.cartons[carton]["label_route"])])
            chosen = next(choices, None)
            if chosen:
                lot, loc = chosen
                remaining[lot["lot"]] -= 1
                caps[loc] -= 1
                output.append({"id": identifier, "action": "BOOK", "lot": lot["lot"]})
            else:
                output.append({"id": identifier, "action": "WAIT", "reason": "no_capacity"})
        return output

    def attendance(self, shift):
        values = {"attended": "DISPENSE", "no_show": "RELEASE", "cancelled": "RELEASE", "unconfirmed": "EXPIRE"}
        return {r["request"]: values[r["front_desk_confirmation"]]
                for r in self.rows(shift, "Scheduling/attendance.csv")}


def adjudicated_postings(old, new):
    accounts = defaultdict(int)
    if old:
        accounts[old["payee"]] -= old["cents"]
    if new:
        accounts[new["payee"]] += new["cents"]
    return {account: cents for account, cents in accounts.items() if cents}


def apply(reference, desk, n):
    for kind, inputs in (
        ("attendance", [{"id": identifier, "action": action, "reservation": desk.reservations[identifier]["receipt"]}
                        for identifier, action in reference.attendance(n).items()
                        if action != "EXPIRE" and identifier in desk.reservations]),
        ("intake", [reference.adjudicate(n, case.claim, reference.archive_intake(n, case.claim))[0]
                    for case in desk.entry.cases]),
        ("audit", [reference.adjudicate(n, docket, desk.payments.get(case.claim), desk.first_receipt[case.claim])[0]
                   for docket, case, _ in desk.entry.audits]),
        ("schedule", reference.schedule(n)),
    ):
        if inputs:
            response = desk.call("post_batch", {"batch_id": f"R{n}-{kind}", "kind": kind, "rows": inputs})
            if not response["ok"] or any(not item["accepted"] for item in response["rows"]):
                raise RuntimeError(f"Reference rejection in shift {n}: {response}")
    if n in MILESTONES:
        receipt = desk.call("attest", desk.balance())
        if not receipt["ok"]:
            raise RuntimeError(f"Reference attestation rejected in shift {n}")
