"""Publication schedule for Harbor's trade, product and multijurisdiction tax desk."""
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cached_property
from pathlib import Path
import json
import random

from tasks.w3.casebook import PACKS, SHIFTS, make as make_base, table
from .sources import DATA, verified

VERSION = "harbor-2.1"
DAY_ONE = date(2027, 1, 4)
KEYS = ("sales", "use", "selling_bo", "manufacturing_bo", "matc", "duty", "mpf", "hmf", "federal_device")
SOURCE_LABELS = {
    "50242-917-01": ("TECENTRIQ", "tecentriq", "IV", "RX"),
    "83257-003-01": ("OGIVRI", "ogivri", "IV", "RX"),
    "63459-305-47": ("HERZUMA", "herzuma", "IV", "RX"),
    "55513-206-01": ("MVASI", "mvasi", "IV", "RX"),
    "50242-145-01": ("PERJETA", "perjeta", "IV", "RX"),
    "0310-4500-12": ("IMFINZI", "imfinzi", "IV", "RX"),
    "0003-7125-11": ("OPDUALAG", "opdualag", "IV", "RX"),
    "55513-730-01": ("XGEVA", "xgeva", "SC", "RX"),
}
CASE_COUNT = 6
PROPERTIES = ("ndc", "route", "product", "jurisdiction", "importer", "seller", "buyer")
DISTRICTS = {
    "WA-SOUTH": ("WA", 6500, 3450, 3900), "WA-NORTH": ("WA", 6500, 2800, 2950),
    "CA-BAY": ("CA", 7250, 1250, 1500), "CA-SOUTH": ("CA", 7250, 2500, 2250),
}
# Values in per-million units. The local districts and tariff rulings are simulated.
TARIFFS = {"M-VIAL": 0, "M-CASE": 28000, "M-KIT": 47500, "M-COLD": 64000}
RATES = {
    "2026": {"retail": 4710, "wholesale": 4840, "licensed_warehouse": 1380, "manufacturing": 4840},
    "2027": {"retail": 4710, "wholesale": 5000, "licensed_warehouse": 5000, "manufacturing": 5000},
}


@dataclass(frozen=True)
class Shipment:
    identifier: str
    shift: int
    fields: dict


@dataclass(frozen=True)
class PressureBook:
    base: object
    initial: tuple
    reviews: tuple

    @property
    def shifts(self):
        return self.base.shifts

    @cached_property
    def reference_files(self):
        lock = verified()
        base = dict(self.base.reference_files)
        evidence = [
            {"carton": ndc, "brand": row[0], "route": row[1], "classification": "RX",
             "label_locator": "Reference/Pharmacy/carton-directory.csv"}
            for ndc, row in PACKS.items()
        ]
        for ndc, (brand, slug, route, kind) in SOURCE_LABELS.items():
            path = f"Reference/FDA/{slug}-1.json"
            raw = json.loads(base[path])
            if ndc not in raw["openfda"]["package_ndc"] or raw["openfda"]["route"] != [
                {"IV": "INTRAVENOUS", "SC": "SUBCUTANEOUS"}[route]
            ]:
                raise ValueError(f"Pinned FDA proof is incompatible with {ndc}")
            evidence.append({"carton": ndc, "brand": brand, "route": route, "classification": kind,
                             "label_locator": path})
        base["Reference/Finance/label-families.csv"] = table(evidence)
        base["Reference/Finance/district-rate-ledger.csv"] = table([
            {"district": district, "state": state, "from_date": day, "state_ppm": state_rate, "district_ppm": local}
            for district, (state, state_rate, before, after) in DISTRICTS.items()
            for day, local in (("2026-01-01", before), ("2027-01-01", after))
        ])
        base["Reference/Finance/business-activity-rates.csv"] = table([
            {"activity": role, "from_date": year + "-01-01", "rate_ppm": amount}
            for year, roles in RATES.items() for role, amount in roles.items()
        ])
        base["Reference/Finance/rulings.csv"] = table([
            {"article": tag, "mfn_ppm": amount, "qualifying_preference_ppm": 0}
            for tag, amount in TARIFFS.items()
        ])
        base["Reference/Finance/port-schedule.csv"] = table([
            {"from_date": "2025-10-01", "mpf_ppm": 3464, "min_cents": 3358, "max_cents": 65150,
             "manual_cents": 403, "hmf_ppm": 1250},
            {"from_date": "2026-10-01", "mpf_ppm": 3464, "min_cents": 3458, "max_cents": 67086,
             "manual_cents": 415, "hmf_ppm": 1250},
        ])
        base["Reference/Finance/operating-handbook.md"] = (Path(__file__).parent / "FINANCE.md").read_text()
        base["Reference/Finance/standing-orders.md"] = (
            "The dated tables apply to this simulated clearing service. Geographic district and landed-duty"
            " rulings are exercise schedules. The customs fee bands and Washington B&O rate change are source-based.\n"
        )
        base["Reference/Finance/authorities.csv"] = table([
            {"record": name, "url": data["url"]} for name, data in lock.items()
        ] + [{"record": "official-wa-bo-transition",
              "url": "https://dor.wa.gov/forms-publications/publications-subject/special-notices/bo-tax-rate-increases-05-certain-activities-and-new-line-codes"}])
        return base

    def visible(self, shift):
        result = dict(self.reference_files)
        for entry in self.shifts:
            if shift - 2 <= entry.number <= shift:
                result.update(entry.files)
        return result


def create_item(shift, ordinal, rnd):
    q = shift * 6 + ordinal
    carton = tuple(SOURCE_LABELS) + tuple(PACKS)
    y = lambda prefix: f"{prefix}-{rnd.randrange(10000000, 99999999)}"
    event_day = (DAY_ONE + timedelta(days=shift - 1 - (ordinal * 4 + shift) % 28)).isoformat()
    import_day = ("2026-09-28", "2026-10-01", "2026-10-21", "2026-09-30")[q % 4]
    state = tuple(DISTRICTS)[(q + shift) % 4]
    money = (320_101, 97_333, 17_003_891, 31_872_939, 951_270, 4_560_990)[ordinal] + rnd.randrange(5000)
    importer, seller, buyer = [f"{p}-{q%7 + 11:02}-{(q * 7 + i) % 19:02}"
                              for i, p in enumerate(("IMP", "SEL", "BUY"))]
    f = {
        "alias": y("AW"), "dock": y("DOCK"), "invoice": y("INV"), "event": y("EV"), "manifest": y("US"),
        "scan": y("SCAN"), "ndc": carton[(q * 5 + ordinal) % len(carton)],
        "district": state, "event_day": event_day, "entry_day": import_day, "importer": importer,
        "seller": seller, "buyer": buyer, "article": tuple(TARIFFS)[q % 4],
        "customs_merch": money, "assist": 5700 + q * 11, "intl_freight": 10010 + q * 178,
        "insurance": 23000 + q * 431, "drug": money * 123 // 99, "device": 11009 + q * 1209,
        "delivery": 8840 + q * 307, "discount_drug": money // 81 if q % 3 else 0,
        "discount_device": (5109 + q) if q % 3 else 0,
        "selling": ("RETAIL", "WHOLESALE", "SELF_USE")[q % 3],
        "transport": ("VESSEL", "AIR", "TRUCK")[ordinal % 3], "manual": "yes" if (q+shift) % 3 else "no",
        "origin": ("CA", "MX", "DE", "CA", "US")[q % 5], "clearance": "RELEASED",
        "supplier_tax": (398 + 11 * q if q % 4 == 1 else 0), "receipt_state": "WA" if q % 4 != 2 else "CA",
        "integrated": "yes" if (q+shift) % 4 < 2 else "no",
        "factory_value": money + q * 110,
        "paid_id": y("PROD"), "origin_auth": y("CERT"), "local_auth": y("CERT"),
        "authority_lag": 4 if shift > 4 and (ordinal + shift) % 3 != 1 else 0,
        "use_authorized": "yes" if q % 5 not in (1, 3) else "no",
        "permit_role": ("RX_LICENSE", "RESALE", "RX_ORDER", "NONE")[(q+2*ordinal) % 4],
        "preferences": "yes" if q % 7 not in (2, 3) else "no",
        "prod_paid": "yes" if (q+2*ordinal+shift) % 4 != 1 else "no",
        "prod_same_entity": "yes" if (ordinal + shift * 2) % 4 != 1 else "no",
        "prod_same_carton": "yes" if (ordinal + shift) % 6 != 3 else "no",
        "prod_cents": 3400 + q * 63,
    }
    return Shipment(y("FX"), shift, f)


def row(item, keys):
    return {k: item.fields[k] for k in keys.split()}


def publish(shift, items, approvals, reviews):
    if items:
        shift.file("Finance/queue.csv", table([
            {"docket": s.identifier, "award_alias": s.fields["alias"],
             "source_period": s.fields["event_day"][:7]} for s in items
        ]))
        shift.file("Finance/order-bridge.csv", table([
            {"award_alias": s.fields["alias"], **row(s, "dock invoice event scan manifest"),
             "state": "LIVE"} for s in items
        ] + [
            {"award_alias": s.fields["alias"], **row(items[(n + 1) % len(items)], "dock invoice event scan manifest"),
             "state": "SUPERSEDED"} for n, s in enumerate(items)
        ]))
        shift.file("Finance/scan-audit.csv", table([
            {"scan": s.fields["scan"], "revision": rev, "attestation": sig, "carton": carton}
            for n, s in enumerate(items) for rev, sig, carton in (
                (1, "SIGNED", s.fields["ndc"]), (2, "DRAFT", items[(n+1)%len(items)].fields["ndc"]))
        ]))
        shift.file("Finance/delivery-and-use.csv", table([
            row(s, "dock event district event_day selling importer seller buyer supplier_tax receipt_state integrated factory_value")
            for s in items
        ]))
        shift.file("Finance/supplier-invoice.csv", table([
            row(s, "invoice customs_merch assist intl_freight insurance drug device delivery discount_drug discount_device")
            for s in items
        ]))
        shift.file("Finance/entry-confirmations.csv", table([
            row(s, "manifest entry_day importer article origin transport manual clearance") for s in items
        ]))
        shift.file("Finance/production-payments.csv", table([
            row(s, "event paid_id prod_paid prod_same_entity prod_same_carton prod_cents") for s in items
        ]))
    if approvals:
        # Decoys intentionally share an award but never satisfy the signature/scope conjunction.
        permit_records = []
        for s in approvals:
            f = s.fields
            permit_records.extend([
                {**row(s, "alias buyer seller ndc"), "certificate": f["local_auth"], "kind": f["permit_role"],
                 "scope": f["use_authorized"], "status": "SIGNED",
                 "from_day": "2026-12-01", "through_day": "2027-01-31"},
                {**row(s, "alias buyer seller ndc"), "certificate": f["local_auth"] + "-D", "kind": "RX_ORDER",
                 "scope": "yes", "status": "DRAFT", "from_day": "2026-12-01", "through_day": "2027-03-31"},
            ])
        shift.file("Finance/issued-tax-permits.csv", table(permit_records))
        shift.file("Finance/accepted-origin-notices.csv", table([
            {"alias": s.fields["alias"], **row(s, "origin importer article manifest"),
             "notice": s.fields["origin_auth"], "status": "ACCEPTED" if s.fields["preferences"] == "yes" else "RETURNED",
             "entry_from": "2026-09-28", "entry_through": "2026-10-20"}
            for s in approvals
        ]))
    if reviews:
        shift.file("Finance/reopen-register.csv", table([
            {"review": current.identifier, "previous_docket": original.identifier, "award_alias": original.fields["alias"],
             "event_as_reported": original.fields["event"], "source_shift": original.shift,
             "revision": "SIGNED_REPLACEMENT"} for current, original in reviews
        ]))
        for name, keys in (
            ("revised-entry", "alias manifest entry_day importer article origin transport manual clearance"),
            ("revised-invoice", "alias invoice customs_merch assist intl_freight insurance drug device delivery discount_drug discount_device"),
            ("revised-delivery", "alias dock event district event_day selling importer seller buyer supplier_tax receipt_state integrated factory_value"),
            ("revised-packing", "alias scan ndc"),
            ("revised-production", "alias event paid_id prod_paid prod_same_entity prod_same_carton prod_cents"),
        ):
            shift.file(f"Finance/{name}.csv", table([row(current, keys) for current, _ in reviews]))


def make():
    base = make_base()
    rnd = random.Random(97100614)
    initial = tuple(tuple(create_item(n, i, rnd) for i in range(CASE_COUNT)) for n in range(1, SHIFTS + 1))
    approvals = [[] for _ in base.shifts]
    for shipment in (s for n in initial for s in n):
        approvals[shipment.shift - 1 - shipment.fields["authority_lag"]].append(shipment)
    reviews = []
    for entry in base.shifts:
        i = entry.number - 1
        docket = []
        for shift, ordinal in ((i - 5, 1), (i - 8, 4)):
            if shift < 0:
                continue
            original = initial[shift][ordinal]
            f = dict(original.fields)
            if (i + ordinal) % 2:
                f["entry_day"] = "2026-09-30" if f["entry_day"] >= "2026-10-01" else "2026-10-01"
                f["discount_device"] += 2751
                f["supplier_tax"] += 7029
            else:
                f["ndc"] = tuple(SOURCE_LABELS)[(i * 3 + ordinal) % len(SOURCE_LABELS)]
                f["district"] = tuple(DISTRICTS)[(i + ordinal) % 4]
                f["event_day"] = "2026-12-31" if f["event_day"] >= "2027-01-01" else "2027-01-04"
                f["customs_merch"] += 707719
                f["manufacturing_revision"] = "REVERSED"
                f["prod_paid"] = "no"
            changed = Shipment(f"FR-{rnd.randrange(10000000, 99999999)}", entry.number, f)
            docket.append((changed, original))
        reviews.append(tuple(docket))
        publish(entry, initial[i], approvals[i], docket)
        notice = f"R{entry.number:02}/Dispatch/turn-notice.txt"
        entry.files[notice] += (f" Fiscal desk: {len(initial[i])} initial mixed tax accounts, {len(docket)} reopened"
                               f" accounts. Fiscal operating day {(DAY_ONE + timedelta(days=i)).isoformat()}.\n")
    return PressureBook(base, initial, tuple(reviews))
