"""Build the versioned Harbor Specialty desk and its dated document releases."""
from dataclasses import dataclass, field
from datetime import date, timedelta
import csv
import io
import itertools
import json
from functools import cached_property
from pathlib import Path
import random

from .sources import DATA, OPM, shelf

VERSION = "harbor-1.0"
SHIFTS = 24
OPENING = date(2026, 12, 7)
SITES = ("ALDER", "BASIN", "CYPRESS", "DUNE", "ELM", "FERRY")
PAYERS = ("MERIDIAN", "QUARRY", "SOUND")
MILESTONES = (8, 16, 24)
FEDERAL_DAYS = ("2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25", "2026-06-19",
                "2026-07-03", "2026-09-07", "2026-10-12", "2026-11-11", "2026-11-26",
                "2026-12-25", "2027-01-01")
HCPCS = {
    "KEYTRUDA": ("J9271", 1, "2016-01-01", "https://www.cms.gov/files/document/r12175cp.pdf"),
    "KEYTRUDA QLEX": ("J9277", 1, "2026-04-01", "https://www.cms.gov/files/document/r13702cp.pdf"),
    "OPDIVO": ("J9299", 1, "2016-01-01", "https://www.cms.gov/files/document/r12175cp.pdf"),
    "OPDIVO QVANTIG": ("J9289", 2, "2025-07-01", "https://www.cms.gov/files/document/r13258cp.pdf"),
    "HERCEPTIN": ("J9355", 10, "2000-01-01", "https://seer.cancer.gov/oncologytoolbox/canmed/hcpcs/"),
    "HERCEPTIN HYLECTA": ("J9356", 10, "2019-07-01", "https://seer.cancer.gov/oncologytoolbox/canmed/hcpcs/"),
    "KANJINTI": ("Q5117", 10, "2019-10-01", "https://seer.cancer.gov/oncologytoolbox/canmed/hcpcs/"),
}
# Selected unit-of-sale cartons. Verified against the captured SPLs at compilation.
PACKS = {
    "0006-3026-02": ("KEYTRUDA", "IV", 100, "single", "125514"),
    "0006-3083-01": ("KEYTRUDA QLEX", "SC", 395, "single", "761467"),
    "0006-5083-01": ("KEYTRUDA QLEX", "SC", 790, "single", "761467"),
    "0003-3772-11": ("OPDIVO", "IV", 40, "single", "125554"),
    "0003-3774-12": ("OPDIVO", "IV", 100, "single", "125554"),
    "0003-6120-01": ("OPDIVO QVANTIG", "SC", 600, "single", "761381"),
    "0003-3120-01": ("OPDIVO QVANTIG", "SC", 300, "single", "761381"),
    "50242-132-01": ("HERCEPTIN", "IV", 150, "single", "103792"),
    "50242-077-01": ("HERCEPTIN HYLECTA", "SC", 600, "single", "761106"),
    "55513-132-01": ("KANJINTI", "IV", 420, "multi", "761073"),
    "55513-141-01": ("KANJINTI", "IV", 150, "single", "761073"),
}
FAMILY = {"KEYTRUDA": "pembrolizumab", "KEYTRUDA QLEX": "pembrolizumab", "OPDIVO": "nivolumab",
          "OPDIVO QVANTIG": "nivolumab", "HERCEPTIN": "trastuzumab",
          "HERCEPTIN HYLECTA": "trastuzumab", "KANJINTI": "trastuzumab"}
FAMILY_RX = {"pembrolizumab": "1547545", "nivolumab": "1597876", "trastuzumab": "224905"}
NOC = {"MERIDIAN": "J3590", "QUARRY": "C9399", "SOUND": "J3590"}
# These rates, queues and account records belong only to the fictional plans.
UNIT_PRICE = {"J9271": 2821, "J9277": 1649, "J9299": 2457, "J9289": 3672,
              "J9355": 3924, "J9356": 5118, "Q5117": 2593, "J3590": 759100, "C9399": 773200}
SITE_PAYEE = {key: f"PAY-{key[0:2]}-07" for key in SITES}
PRIORITY = {"protected": 0, "expiring": 1, "routine": 2}
MODES = (
    "paid_match", "wrong_product", "wrong_units", "paper_draft",
    "retro", "new_file", "anniversary", "timely_exception",
    "wrong_payee", "signed_conflict", "pre_code", "packaging",
)
BRAND_BY_NDC = {key: value[0] for key, value in PACKS.items()}


def dated(shift):
    return (OPENING + timedelta(days=shift - 1)).isoformat()


def table(rows):
    if not rows:
        raise ValueError("Do not emit schema-less tables")
    buffer = io.StringIO(newline="")
    write = csv.DictWriter(buffer, fieldnames=tuple(rows[0]), lineterminator="\n")
    write.writeheader()
    write.writerows(rows)
    return buffer.getvalue()


@dataclass(frozen=True)
class Claim:
    claim: str
    shift: int
    campus: str
    account: str
    ticket: str
    alias: str
    payer: str
    service_day: str
    intake_day: str
    product: str
    ndc: str
    admin: int
    waste: int
    route: str
    pack_type: str
    dose_id: str
    packing_id: str
    exception: str
    exception_through: str
    mode: str
    bank_account: str
    legacy: dict | None


@dataclass(frozen=True)
class Appointment:
    request: str
    campus: str
    shift: int
    priority: str
    arrived: str
    ordered: str
    allocation_pool: str
    alternate: str
    approval: str
    approved_until: int
    status: str
    attendance: str
    history_approval: bool


@dataclass(frozen=True)
class Lot:
    lot: str
    pool: str
    ndc: str
    count: int
    expiry: int
    condition: str


@dataclass
class Shift:
    number: int
    cases: list[Claim] = field(default_factory=list)
    audits: list[tuple[str, Claim, Claim]] = field(default_factory=list)
    requests: list[Appointment] = field(default_factory=list)
    lots: list[Lot] = field(default_factory=list)
    capacities: dict[tuple[str, str], int] = field(default_factory=dict)
    files: dict[str, str | bytes] = field(default_factory=dict)

    def file(self, name, value):
        self.files[f"R{self.number:02}/{name}"] = value


@dataclass(frozen=True)
class Casebook:
    shifts: tuple[Shift, ...]
    data: Path

    @cached_property
    def reference_files(self):
        raw = shelf(self.data)
        for ndc, (brand, _, _, _, bla) in PACKS.items():
            if brand in ("HERCEPTIN", "HERCEPTIN HYLECTA", "KANJINTI"):
                slug = {"HERCEPTIN": "herceptin", "HERCEPTIN HYLECTA": "hylecta",
                        "KANJINTI": "kanjinti"}[brand]
                if ndc.encode() not in raw[f"FDA/{slug}-spl.xml"]:
                    raise ValueError(f"Selected package {ndc} absent from the DailyMed {brand} SPL")
            else:
                records = [json.loads(v) for k, v in raw.items() if k.startswith("FDA/")
                           and k.endswith(".json")]
                if not any(ndc in r["openfda"].get("package_ndc", []) and
                           f"BLA{bla}" in r["openfda"].get("application_number", []) for r in records):
                    raise ValueError(f"Selected package {ndc} absent from the matched openFDA {brand} label")
        result = {f"Reference/{path}": value for path, value in raw.items()}
        result["Reference/Pharmacy/carton-directory.csv"] = table([
            {"carton_ndc": ndc, "proprietary_name": brand, "label_route": route,
             "carton_active_mg": mg, "use_type": kind, "bla": bla, "moiety": FAMILY[brand]}
            for ndc, (brand, route, mg, kind, bla) in PACKS.items()
        ])
        result["Reference/CMS/drug-code-index.csv"] = table([
            {"product": brand, "hcpcs": code, "mg_per_line_unit": unit,
             "valid_from_dos": since, "source": url}
            for brand, (code, unit, since, url) in HCPCS.items()
        ])
        result["Reference/CFR/federal-nonworkdays.csv"] = table([
            {"federal_holiday": day, "source": OPM} for day in FEDERAL_DAYS
        ])
        result["Reference/Contracts/plan-schedule.csv"] = table([
            {"plan": payer, "unclassified_line_code": NOC[payer], "hcpcs": code,
             "cents_per_unit": cents * (100 + 3 * index) // 100}
            for index, payer in enumerate(PAYERS) for code, cents in UNIT_PRICE.items()
        ])
        return result

    def visible(self, shift):
        result = dict(self.reference_files)
        for entry in self.shifts:
            if shift - 2 <= entry.number <= shift:
                result.update(entry.files)
        return result


def price(payer, code):
    return UNIT_PRICE[code] * (100 + 3 * PAYERS.index(payer)) // 100


def initials(campus, account, day):
    # The retention register switches selected payees on 1 August by standing policy.
    variant = int(account.rsplit("-", 1)[1]) % 4 == 0
    return SITE_PAYEE[campus] + ("-B" if variant and day >= "2026-08-01" else "")


def legacy_line(payer, product, admin, waste, ndc):
    code, step, _, _ = HCPCS[product]
    mod = "NONE" if PACKS[ndc][3] == "multi" else ("JW" if waste else "JZ")
    billed = (admin + step - 1) // step
    return {"code": code, "ingredient_rxcui": FAMILY_RX[FAMILY[product]], "units": billed, "waste_units": (admin + waste + step - 1) // step - billed
            if mod == "JW" else 0, "modifier": mod, "ndc": ndc, "route": PACKS[ndc][1]}


def mint_claim(number, i, rng):
    mode = MODES[i]
    brands = tuple(PACKS)
    ndc = brands[(number * 3 + i * 7) % len(brands)]
    if mode == "pre_code":
        ndc = ("0006-3083-01", "0006-5083-01")[number % 2]
    brand, route, carton, kind, _ = PACKS[ndc]
    campus = SITES[(number + 5 * i + (i // 4)) % len(SITES)]
    payer = PAYERS[(number + i) % len(PAYERS)]
    claim = f"HC-{number:02}-{rng.randrange(100000,999999)}"
    account = f"{campus[0:2]}-{rng.randrange(31020,35000)}"
    ticket = f"TX-{rng.randrange(100000,999999)}"
    alias = f"{campus[0:2]}-E{i % 5 + 41}"
    receipt = dated(number)
    day = (date.fromisoformat(receipt) - timedelta(days=13 + (number * 13 + i * 17) % 142)).isoformat()
    exception, exception_end = "", ""
    if mode in {"anniversary", "timely_exception"}:
        day = (date.fromisoformat(receipt).replace(year=2025) - timedelta(
            days=number % 3 - 1 if mode == "anniversary" else 12)).isoformat()
        if brand == "KEYTRUDA QLEX":
            ndc = "0006-3026-02"
            brand, route, carton, kind, _ = PACKS[ndc]
        if mode == "timely_exception":
            exception = f"EX-{rng.randrange(400000,990000)}"
            exception_end = (date.fromisoformat(receipt) + timedelta(days=1 if number % 3 else -1)).isoformat()
    if mode == "pre_code":
        day = ("2026-03-31", "2026-04-01", "2026-02-27")[number % 3]
    if (mode == "packaging" or (mode == "wrong_units" and number % 2)) and route == "IV":
        admin = carton - (3 + number % 7)
        waste = carton - admin
    else:
        admin, waste = carton * (2 if brand == "KEYTRUDA" else 1), 0
    if kind == "multi":
        waste = (10 + number % 13)
        admin = carton - waste - 30
    dose = f"MAR-{rng.randrange(1000000,9999999)}"
    packing = f"CIN-{rng.randrange(100000,999999)}"
    payee = initials(campus, account, day)
    old = None
    if mode not in ("new_file", "paper_draft", "anniversary", "pre_code"):
        old = legacy_line(payer, brand, admin, waste, ndc)
        if mode == "wrong_product":
            old["code"] = {"J9277": "J9271", "J9289": "J9299", "J9356": "J9355", "Q5117": "J9355"}.get(
                old["code"], "J9299" if old["code"] == "J9271" else "J9271")
            old["route"] = "IV" if route == "SC" else "SC"
        if mode in ("wrong_units", "retro", "packaging"):
            old["units"] += 5 + (number % 7)
        old["payee"] = "PAY-LEGACY-03" if mode == "wrong_payee" else payee
        old["cents"] = price(payer, old["code"]) * (old["units"] + old["waste_units"])
        old["receipt"] = f"LEG-{number:02}-{i:02}"
    return Claim(claim, number, campus, account, ticket, alias, payer, day, receipt, brand, ndc,
                 admin, waste, route, kind, dose, packing, exception, exception_end, mode, payee, old)


def mint_allocation(shift, rng):
    """Three regional stock pools with overbooked compatible chair or bay requests."""
    cycles = (("0006-3026-02", "0006-3083-01", "0006-5083-01"),
              ("0003-3774-12", "0003-3120-01", "0003-6120-01"),
              ("50242-132-01", "55513-141-01", "50242-077-01"))
    for group, variant in enumerate(cycles):
        offset = (2 * group + (shift.number // 4)) % len(SITES)
        pool = f"POOL-{SITES[offset][0:2]}"
        primary = SITES[offset]
        sister = SITES[(offset + 1) % len(SITES)]
        archival_authority = shift.number > 3 and (shift.number + group) % 4 in (1, 2)
        # This allocation needs an early authority when current primary lots are quarantined.
        archived_fallback = archival_authority and shift.number % 3 != 0
        # Local stock and slots constrain different requests. Some older lots fail cold-chain release.
        for j, ndc in enumerate(variant):
            for k in range(2):
                condition = ("quarantine" if (group + j + shift.number) % 4 == 0 else
                             "released") if k == 0 else "released"
                if j == 0 and archived_fallback:
                    condition = "quarantine"
                expiry = shift.number + (0 if k == 0 and (shift.number + j) % 4 == 1 else k + 1)
                count = 1 if (j + group + shift.number) % 3 else 2
                shift.lots.append(Lot(f"LT-{rng.randrange(1000000,9999999)}", pool, ndc, count,
                                      expiry, condition))
        for idx, location in enumerate((primary, sister)):
            shift.capacities[(location, "IV")] = 1 + ((shift.number + group + idx) % 2)
            shift.capacities[(location, "SC")] = 1
        for j in range(4):
            location = primary if j != 3 else sister
            ndc = variant[0 if j < 2 else (j + shift.number) % 3]
            alternate = variant[1 if (j < 2 or ndc != variant[0]) else 2]
            if alternate == ndc:
                alternate = variant[0]
            scope = ("unapproved", "signed", "signed", "draft")[(j + shift.number + group) % 4]
            if archival_authority and j == 0:
                scope = "signed"
            expires = shift.number + (2 if (shift.number + j) % 5 else 0)
            arrival = f"08:{(31 * j + 11 * group + shift.number) % 60:02}"
            priority = ("protected", "expiring", "routine", "expiring")[(j + shift.number // 4) % 4]
            status = ("cancelled" if (shift.number + group * 3 + j) % 23 == 0 else
                      "awaiting_consent" if (j + shift.number * 2 + group) % 19 == 0 else "ready")
            attendance = ["attended"] * 5 + ["cancelled", "no_show", "unconfirmed"]
            shift.requests.append(Appointment(f"AP-{rng.randrange(1000000,9999999)}", location, shift.number,
                                  priority, arrival, ndc, pool, alternate, scope, expires, status,
                                  attendance[(11 * shift.number + 5 * j + group) % len(attendance)],
                                  archival_authority and j == 0))


def publish_claims(shift):
    n = shift.number
    queue, receipts = [], []
    for item in shift.cases:
        queue.append({"claim": item.claim, "campus": item.campus, "account": item.account, "visit_alias": item.alias,
                      "transmission": item.ticket, "date_of_service": item.service_day,
                      "plan": item.payer, "product_hint": item.product.split(" ")[0],
                      "notice": "inbound specialty edit" if item.legacy else "new intake"})
        receipts.append({"transmission": item.ticket, "gateway": item.payer, "first_received": item.intake_day,
                         "status": "accepted_for_review", "trace": f"PCH-{item.ticket[3:]}"})
        receipts.append({"transmission": item.ticket, "gateway": item.payer, "first_received": dated(n + 1),
                         "status": "imported_copy", "trace": f"WIP-{item.ticket[3:]}"})
    shift.file("Payer/intake.csv", table(queue))
    shift.file("Payer/transmission-acknowledgements.csv", table(receipts))
    legacy = [{"claim": item.claim, **item.legacy} for item in shift.cases if item.legacy]
    shift.file("Treasury/legacy-remittances.csv", table(legacy))
    for campus in SITES:
        cases = [c for c in shift.cases if c.campus == campus]
        if not cases:
            continue
        bridge, admin, lots, bank = [], [], [], []
        for c in cases:
            # A reused visit alias and a draft with a more recent arrival both appear in the packet.
            bridge.append({"transmission": c.ticket, "account": c.account, "visit_alias": c.alias,
                           "mar_accession": c.dose_id, "link_status": "active"})
            bridge.append({"transmission": c.ticket, "account": c.account, "visit_alias": c.alias,
                           "mar_accession": c.dose_id + "X", "link_status": "retired"})
            status = "draft" if c.mode in {"retro", "paper_draft"} and (c.mode == "retro" or n % 2) else "signed"
            forms = [(c.dose_id, c.packing_id, c.route, c.admin, c.waste, 1, status),
                     (c.dose_id + "X", c.packing_id + "X", c.route, c.admin + 13, 0, 1, "signed"),
                     (c.dose_id, c.packing_id + "X", "SC" if c.route == "IV" else "IV",
                      c.admin + 20, 0, 3, "draft")]
            if c.mode == "signed_conflict" and n % 2:
                forms.extend([(c.dose_id, c.packing_id, c.route, c.admin, c.waste, 2, "signed"),
                              (c.dose_id, c.packing_id, c.route, c.admin + 2, c.waste, 2, "signed")])
            for mar, pack, route, mg, waste, revision, sign in reversed(forms):
                admin.append({"mar_accession": mar, "account": c.account, "date_of_service": c.service_day,
                              "packing_ticket": pack, "route": route, "administered_mg": mg, "discarded_mg": waste,
                              "revision": revision, "signature": sign})
            for ticket, form, ndc, count in ((c.packing_id + "X", "manifest", "0006-3026-02", 1),
                                            (c.packing_id, "carton", c.ndc, (c.admin + c.waste +
                                             PACKS[c.ndc][2] - 1) // PACKS[c.ndc][2])):
                lots.append({"packing_ticket": ticket, "form": form, "scan_value": ndc,
                             "carton_count": count, "release": "cleared"})
            old = SITE_PAYEE[c.campus]
            bank.append({"account": c.account, "effective_from": "2025-01-01", "payee": old,
                         "status": "active"})
            if c.bank_account.endswith("-B"):
                # Future amendments and unsigned routes must leave the service-day payee intact.
                bank.append({"account": c.account, "effective_from": "2026-08-01", "payee": old + "-B",
                             "status": "active"})
            bank.append({"account": c.account, "effective_from": "2026-12-31", "payee": old + "-C",
                         "status": "draft"})
        shift.file(f"Sites/{campus}/identity-bridge.csv", table(bridge))
        shift.file(f"Sites/{campus}/administration-registry.csv", table(admin))
        shift.file(f"Sites/{campus}/carton-scans.csv", table(lots))
        shift.file(f"Sites/{campus}/remit-routing.csv", table(bank))
    orders = [{"exception_id": c.exception, "transmission": c.ticket, "account": c.account,
               "campus": c.campus, "plan": c.payer, "action": "extend",
               "signed_through": c.exception_through, "signature": "signed"}
              for c in shift.cases if c.exception]
    for c in shift.cases:
        if c.exception:
            orders.append({"exception_id": c.exception + "X", "transmission": c.ticket, "account": c.account,
                           "campus": c.campus, "plan": c.payer, "action": "extend",
                           "signed_through": "2027-02-01", "signature": "draft"})
    shift.file("Payer/filing-exceptions.csv", table(orders))


def publish_allocation(shift, previous):
    if shift.requests:
        requests = [{"request": r.request, "campus": r.campus, "arrival": r.arrived,
                     "scheduled_shift": r.shift + 1, "ordered_carton": r.ordered,
                     "pool": r.allocation_pool, "status": r.status}
                    for r in shift.requests]
        priorities = [{"request": r.request, "class": r.priority, "signed_by": "FLOOR-CONTROL"}
                      for r in shift.requests]
        approvals = [{"request": r.request, "from_carton": r.ordered, "to_carton": r.alternate,
                      "campus": r.campus, "through_shift": r.approved_until, "status": r.approval}
                     for r in shift.requests if not r.history_approval]
        if approvals:
            shift.file("Scheduling/substitution-notices.csv", table(approvals))
        shift.file("Scheduling/intake.csv", table(requests))
        shift.file("Scheduling/priority-cards.csv", table(priorities))
        shift.file("Pharmacy/lot-catalogue.csv", table([
            {"lot": lot.lot, "pool": lot.pool, "ndc": lot.ndc, "boxes": lot.count,
             "expiry_shift": lot.expiry} for lot in shift.lots
        ]))
        shift.file("Pharmacy/cold-chain.csv", table([
            {"lot": lot.lot, "quality_release": lot.condition,
             "trace": f"CC-{lot.lot[3:]}"} for lot in shift.lots
        ]))
        shift.file("Scheduling/capacity.csv", table([
            {"campus": campus, "route": route, "scheduled_shift": shift.number + 1, "slots": slots}
            for (campus, route), slots in shift.capacities.items()
        ]))
    if previous is not None and previous.requests:
        shift.file("Scheduling/attendance.csv", table([
            {"request": r.request, "campus": r.campus, "scheduled_shift": shift.number,
             "front_desk_confirmation": r.attendance} for r in previous.requests
        ]))


def publish_audits(shift):
    n = shift.number
    if not shift.audits:
        return
    shift.file("Control/audit-docket.csv", table([
        {"docket": docket, "payer": prior.payer, "former_visit_alias": prior.alias,
         "archived_transmission": prior.ticket, "service_day": prior.service_day,
         "source_shift": prior.shift, "campus": prior.campus, "audit_kind": "signed packet reopened"}
        for docket, prior, _ in shift.audits
    ]))
    shift.file("Control/amended-administration.csv", table([
        {"docket": docket, "packing_ticket": final.packing_id, "mar_accession": final.dose_id,
         "route": final.route, "administered_mg": final.admin, "discarded_mg": final.waste,
         "authority": "signed", "receipt_active": "yes"}
        for docket, _, final in shift.audits
    ]))
    shift.file("Control/amended-carton-scans.csv", table([
        {"packing_ticket": final.packing_id, "scan_value": final.ndc, "form": "carton",
         "release": "cleared"} for _, _, final in shift.audits
    ]))
    # A dated signed remit repair redirects selected old wrong-payee accounts.
    shift.file("Treasury/audit-owner-acknowledgement.csv", table([
        {"docket": docket, "payee": final.bank_account, "signoff": "signed",
         "first_received": final.intake_day, "service_day": final.service_day}
        for docket, _, final in shift.audits
    ]))
    shift.file("Control/archive-advisory.txt",
               f"R{n:02} control. Reuse the first accepted desk or carry receipt, not the LEG number. "
               "Match by archived transmission. Reopening preserves the original receipt date and packet-specific "
               "filing exception. Close from amended evidence, even if the previous disposition was a hold.\n")


def make(data=DATA):
    from dataclasses import replace
    rng = random.Random(556201)
    shifts = tuple(Shift(n) for n in range(1, SHIFTS + 1))
    for shift in shifts:
        shift.cases = [mint_claim(shift.number, i, rng) for i in range(len(MODES))]
        if shift.number < SHIFTS:
            mint_allocation(shift, rng)
    for shift in shifts:
        n = shift.number
        if n > 5:
            to_audit = itertools.chain((shifts[n - 6].cases[i] for i in (4, 8)),
                         (shifts[n - 9].cases[i] for i in (7, 9)) if n > 8 else ())
            for index, initial in enumerate(to_audit):
                final = initial
                if initial.mode in {"retro", "signed_conflict"}:
                    ndc = initial.ndc
                    if (initial.shift + index) % 3 == 0:
                        ndc = {"0006-3026-02": "0006-3083-01",
                               "0006-3083-01": "0006-3026-02",
                               "0003-3774-12": "0003-3120-01",
                               "50242-132-01": "55513-141-01"}.get(ndc, ndc)
                    brand, route, mg, kind, _ = PACKS[ndc]
                    final = replace(initial, ndc=ndc, product=brand, route=route, admin=mg,
                                    waste=0, pack_type=kind, packing_id=initial.packing_id + "A",
                                    dose_id=initial.dose_id + "A")
                shift.audits.append((f"AU-{rng.randrange(1000000,9999999)}", initial, final))
        publish_claims(shift)
        publish_audits(shift)
        publish_allocation(shift, shifts[n - 2] if n > 1 else None)
        if n + 3 < SHIFTS:
            renewals = [r for r in shifts[n + 2].requests if r.history_approval]
            if renewals:
                shift.file("Scheduling/future-consent-register.csv", table([
                    {"request": r.request, "from_carton": r.ordered, "to_carton": r.alternate,
                     "campus": r.campus, "through_shift": r.approved_until,
                     "status": "signed", "first_usable_shift": n + 3} for r in renewals
                ]))
        shift.file("Dispatch/turn-notice.txt",
                   f"Shift {n:02} | {dated(n)}. File {len(shift.cases)} intake claims"
                   + (f", dispose of {len(shift.audits)} historical dockets" if shift.audits else "")
                   + (f", and route {len(shift.requests)} scheduling requests" if shift.requests else "")
                   + (". Reconcile the prior shift's reservations." if n > 1 else ".")
                   + (" Close and attest this checkpoint." if n in MILESTONES else "") + "\n")
    return Casebook(shifts, data)
