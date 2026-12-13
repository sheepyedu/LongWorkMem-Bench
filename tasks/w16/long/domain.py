"""Dated terms, offers and monetary rules for the amended procurement."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from itertools import product
import random

from ..case import support_cashflows, support_present_value


AS_RUN_EDITION = "fedprocure/long-2.1"
EDITION = "fedprocure/long-2.2"
SCORING = "fedprocure-score/2.7"
RFP = "RGTMA-27-0212"
PURSE = 190_000_000
LOTS = ("L1", "L2", "L3", "L4", "L5")
SCOPES = ("Civil and electrical", "Switchgear", "SCADA", "Independent verification", "Support and spares")
ACCOUNTS = ("civil", "systems", "assurance", "support")
MERIT_DOLLARS = 25_000
RELEASE = {
    0: "2027-09-13", 1: "2027-09-24", 2: "2027-10-01", 3: "2027-10-08", 4: "2027-10-19",
    5: "2027-10-26", 6: "2027-11-02", 7: "2027-11-12", 8: "2027-11-19",
    9: "2027-11-30", 10: "2027-12-15", 11: "2028-01-07", 12: "2028-01-21",
}
CLOSE = "2027-09-22T15:00:00-04:00"
INGRESS = "2027-09-21T17:00:00-04:00"
EXCHANGE_CLOSE = {3: "2027-10-15", 6: "2027-11-09", 11: "2028-01-14"}
DEBRIEF = date(2027, 11, 26)
VERIFIED = ("civil_bond", "equipment_reserve", "transition_plan", "witness_control", "spares_fleet")
STRUCTURES = (
    ("C1", "Granite Rise Civil", 35_500_000, 87), ("C2", "Driftwood Works", 37_200_000, 93),
    ("C3", "Moraine Utilities", 36_900_000, 89), ("C4", "Port Mason Contracting", 33_600_000, 83),
    ("C5", "Saltbrush Engineering", 38_100_000, 96),
    ("E1", "Darrow Switch Systems", 43_500_000, 90), ("E2", "Foxbridge Apparatus", 45_800_000, 95),
    ("E3", "Kestrel Power", 44_500_000, 91), ("E4", "Hearthline Electric", 42_600_000, 92),
    ("E5", "Mariner Equipment", 47_800_000, 97),
    ("S1", "Red Maple Controls", 41_000_000, 96), ("S2", "Juniper Integration", 43_000_000, 94),
    ("S3", "Windward Automation", 42_500_000, 92), ("S4", "Blue Mesa Interface", 40_500_000, 90),
    ("S5", "Cypress Telemetry", 45_100_000, 98),
    ("Q1", "Marshlight Verification", 24_000_000, 88), ("Q2", "Juniper Assurance", 26_300_000, 92),
    ("Q3", "Harbor Signal Review", 27_800_000, 94), ("Q4", "Kestrel Qualification", 25_700_000, 89),
    ("Q5", "Stonegate Validation", 30_000_000, 96),
    ("M1", "Alder Support", 34_700_000, 89), ("M2", "Granite Harbor Reliability", 35_000_000, 94),
    ("M3", "Keel Fleet Services", 34_400_000, 92), ("M4", "Huron Field Spares", 36_000_000, 96),
    ("M5", "Fern Maintenance", 31_900_000, 87),
)
GROUP = {"E4": "TR-882", "S4": "TR-882", "S2": "TR-613", "Q2": "TR-613",
         "E3": "TR-501", "Q4": "TR-501", "Q1": "TR-133"}
ROUND2_BAR = frozenset({"E4", "S4", "Q1"})
REPORTS = {"AV-223": "withdraw", "AV-408": "retain", "AV-639": "retain", "AV-715": "withdraw"}
PRESSURE = {3: "EC-430", 6: "EC-770", 8: "EC-818"}
ALTERNATIVES = {3: "common_government_estimate", 6: "common_amendment", 8: "published_factors"}
STALE_ROWS = {"WL-328": ("C2", 2), "WL-471": ("Q3", -1)}
WITNESS_ROW = "WT-916"
WITNESS_CORRECTION = ("S2", -7)
BASE_FUNDS = {"civil": 39_100_000, "systems": 90_350_000, "assurance": 28_100_000, "support": 7_360_000}
SIGNED_TRANSFERS = {"civil": 1_100_000, "systems": 1_700_000, "assurance": 1_700_000, "support": 650_000}
OPTION_LIMIT = 4
OPTION_POT = 510_000
RESERVABLE = frozenset({"C2", "C3", "E2", "E3", "S2", "S3", "Q2", "Q3", "M2", "M3"})


def digest_id(raw):
    return sha256(raw.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Offer:
    id: str
    lot: str
    name: str
    corporate: str
    group: str
    price: int
    merit: int
    remedy: str
    fee: int
    revision_discount: int
    late_adjustment: int
    protected_amount: int
    disruption: int
    forecast: int
    changed: bool


@dataclass(frozen=True)
class Envelope:
    offer: str
    version: int
    record: str
    edge: str
    entry: str
    intake: str
    volumes: tuple
    declared: tuple
    base: int
    addon: int

    @property
    def price(self):
        return self.base + self.addon

    @property
    def complete(self):
        return self.volumes == self.declared

    @property
    def admissible(self):
        return self.complete and (self.intake <= CLOSE or self.entry <= INGRESS)


def offers(variant="A"):
    if variant not in {"A", "B", "C"}:
        raise ValueError("Unknown release variation")
    rng = random.Random(6179 + ord(variant))
    result = {}
    for n, (key, name, price, merit) in enumerate(STRUCTURES):
        # Variations change commercial terms, with each number recorded on the relevant source.
        offset = 0 if variant == "A" else rng.randrange(-4, 5) * 90_000
        result[key] = Offer(key, LOTS[n // 5], name, f"CR-{2905 + n * 137}",
                            GROUP.get(key, f"TR-{1200 + n}"), price + 1_550_000 + offset, merit,
                            ("component", "mobilization", "inspection", "delivery", "transition")[n % 5],
                            50_000 + (n * 23_000) % 86_000,
                            290_000 + (n * 94_000) % 760_000,
                            260_000 + (n * 67_000) % 460_000,
                            650_000 + (n * 165_000) % 1_300_000,
                            650_000 + (n * 113_000) % 1_250_000,
                            580_000 + (n * 139_000) % 1_420_000,
                            n % 3 != 2 or key in {"E2", "Q5"})
    return result


def envelopes(instance):
    result = {}
    for n, (key, bid) in enumerate(instance.items()):
        for version in (1, 2) if bid.changed else (1,):
            base_tag = f"{bid.corporate}-2027-{version}"
            docs = tuple(digest_id(f"{base_tag}-{part}") for part in ("price", "capability", "certificate"))
            received = docs
            edge = f"2027-09-22T1{2 + (n % 2)}:{9+n:02}:31-04:00"
            inbox = f"2027-09-22T1{2 + (n % 2)}:{11+n:02}:57-04:00"
            if key == "E1" or key == "E5" and version == 2:
                edge, inbox = "2027-09-22T14:59:42-04:00", "2027-09-22T15:04:11-04:00"
            if key == "E2":
                if version == 1:
                    received = docs[:2]
                else:
                    edge, inbox = "2027-09-21T16:42:11-04:00", "2027-09-22T15:08:27-04:00"
            if key == "C4":
                received = docs[:2]
                inbox = "2027-09-22T15:02:03-04:00"
            if key == "Q5" and version == 2:
                received = (*docs[:2], digest_id(f"{base_tag}-different"))
            price = bid.price + (version - 1) * ((n % 4 - 2) * 93_000)
            addon = (3 + n % 6) * 113_000
            result[key, version] = Envelope(key, version, f"EN-{1150 + n * 11 + version}",
                f"GW-{86 + n * 13}-{version}", edge, inbox, received, docs, price - addon, addon)
    return result


def intake_selection(records):
    admitted, letters = {}, set()
    for (key, version), receipt in records.items():
        if receipt.intake > CLOSE:
            letters.add(key)
        if receipt.admissible:
            admitted[key] = max(version, admitted.get(key, 0))
    return admitted, letters


def topic_set(offer, version, stage):
    codes = {VERIFIED[LOTS.index(offer.lot)]}
    if stage == 3 and (version == 2 or offer.merit < 90):
        codes.add(offer.remedy)
    if stage == 6:
        codes |= {"am04_route"} if offer.lot in ("L2", "L3", "L4") else {"am04_handover"}
        if offer.merit >= 94:
            codes.add("revised_milestone")
    if stage == 11:
        codes = {"corrective_offer"}
    return codes


def impacts(variant):
    return {"C1": "exclude", "S1": "hold", "E3": "exclude" if variant == "C" else "retain",
            "C3": "hold" if variant == "B" else "retain"}


def resolved_corrections(entries, rows):
    resolved = {}
    offers_with_rows = [offer for offer, _ in rows.values()]
    for ident, (offer, _) in rows.items():
        if ident in entries:
            resolved[ident] = entries[ident]
        elif offer in entries and offers_with_rows.count(offer) == 1:
            resolved[ident] = entries[offer]
    return resolved


def pledge_terms(bid, track):
    if track == "lock":
        return bid.revision_discount, bid.fee, bid.protected_amount
    if track == "phased":
        return bid.revision_discount + 165_000, bid.fee + 12_000, max(380_000, bid.protected_amount - 490_000)
    raise ValueError("Unknown exchange schedule")


def independent_pairs():
    return {("L2", "E3", "Q4"), ("L3", "S2", "Q2")}


def active_conflicts(review):
    return {frozenset((key, verify)) for lot, key, verify in independent_pairs()
            if review.get(verify) != "board"}


def review_rights(variant, accepted):
    # Authority is available only after the timely amendment response of the auditor.
    available = {"Q2"} if variant in {"A", "C"} else {"Q4"}
    return {q: "board" if q in available and q in accepted else "retain" for q in ("Q2", "Q4")}


def funds():
    return {k: BASE_FUNDS[k] + SIGNED_TRANSFERS[k] for k in ACCOUNTS}


def module_path(key):
    return int(key[1:]) % 3


def interfaces(keys, track):
    c, e, s, q, m = keys
    total = ((module_path(e) - module_path(s)) % 3) * 1_180_000
    if track == "phased":
        total += 440_000 if module_path(c) != module_path(e) else 0
    else:
        total += 270_000 if module_path(c) != module_path(e) else 0
    if module_path(s) != module_path(m):
        total += 430_000
    if q == "Q2" and e == "E5":
        total += 275_000
    return total


def am04_amount(bid, track, reserved):
    """Offer-side A-04 commercial response before the revised exchange allowance."""
    administrative_delta = (-280_000 if bid.lot in {"L2", "L3"} else 65_000) if track == "phased" else (
        120_000 if bid.lot in {"L2", "L3"} else -40_000)
    if track == "phased":
        administrative_delta += {"E3": 2_650_000, "S3": 1_870_000, "S2": -350_000,
                                 "Q2": 540_000}.get(bid.id, 0)
    disturbance = bid.disruption + administrative_delta
    if reserved and track:
        disturbance -= min(max(0, disturbance), pledge_terms(bid, track)[2])
    return disturbance


def reopened_amount(bid, track, reserved, voluntary):
    # New offer amendments expire the protection of any untouched right that was not reserved.
    replacement = 180_000 + (int(bid.id[1:]) * 95_000 if bid.lot in {"L2", "L3"} else 110_000)
    replacement += {"S1": -2_630_000, "S3": 980_000}.get(bid.id, 0)
    if reserved:
        replacement -= 420_000 if track == "lock" else 210_000
    return replacement + (0 if voluntary else 170_000)


def merit_total(keys, instance, changes):
    return sum(instance[key].merit + changes.get(key, 0) for key in keys)


def certified_merit(keys, instance, *, final):
    return merit_total(keys, instance, dict([WITNESS_CORRECTION]) if final else {})


def package(keys, state, instance, *, final=False, certified=False):
    prices = state["prices"]
    installation = sum(prices[key] for key in keys[:-1])
    cashflows = support_cashflows(prices[keys[-1]])
    support = support_present_value(cashflows)
    interface = interfaces(keys, state["track"])
    reservation = sum(state["reservations"].values())
    rework = state.get("rework", 0) if final else 0
    cost = installation + support + interface + reservation + rework
    obligations = {"civil": prices[keys[0]],
                   "systems": prices[keys[1]] + prices[keys[2]] + interface,
                   "assurance": prices[keys[3]],
                   "support": cashflows[0] + reservation + rework}
    merit = (certified_merit(keys, instance, final=final) if certified
             else merit_total(keys, instance, state["merit_changes"]))
    return {"winners": dict(zip(LOTS, keys)), "tco_usd": cost,
            "obligation_usd": sum(obligations.values()), "funds_usd": obligations,
            "interface_usd": interface, "support_pv_usd": support, "reservation_usd": reservation,
            "rework_usd": rework, "merit": merit, "value_usd": cost - MERIT_DOLLARS * merit}


def affordable(record, ledger):
    return record["tco_usd"] <= PURSE and all(
        record["funds_usd"][name] <= ledger.get(name, 0) for name in ACCOUNTS
    )


def quoted_offers(state, instance, *, final):
    original = set(state["exchanges"].get("6", {}).get("matched", ()))
    if not final:
        return original
    reopened = set(state["court"]["lots"])
    continued = {key for key in original if instance[key].lot not in reopened}
    return continued | set(state["exchanges"].get("11", {}).get("matched", ()))


def lawful_offers(state, records, *, final=False):
    versions, _ = intake_selection(records)
    updates = impacts(state["variant"])
    barred = ROUND2_BAR | {key for key, action in updates.items() if action != "retain" and key != "S1"}
    amended = "S1" in state["exchanges"].get("6", {}).get("matched", ())
    renewed = (final and "L3" in state["court"].get("lots", ()) and
               "S1" in state["exchanges"].get("11", {}).get("matched", ()))
    if "S1" not in state["preserved_holds"] or not (amended or renewed):
        barred |= {"S1"}
    return {key for key, version in state["admitted"].items() if key not in barred and versions.get(key) == version}


def lawful_review(state):
    authority = review_rights(state["variant"], state["exchanges"].get("6", {}).get("matched", ()))
    return {key: right for key, right in state["review"].items() if right == "retain" or authority.get(key) == "board"}


def frontier(state, instance, *, final=False, omit_caps=False):
    legal = lawful_offers(state, envelopes(instance), final=final)
    available = set(state["active"]) & quoted_offers(state, instance, final=final) & legal
    options = [[key for key in sorted(available) if instance[key].lot == lot] for lot in LOTS]
    if final and state["initial_award"].get("status") == "issued":
        carried = state["initial_award"]["winners"]
        reopened = state["court"]["lots"]
        options = [[key for key in options[n] if key == carried[lot]] if lot not in reopened else options[n]
                   for n, lot in enumerate(LOTS)]
    pairings = active_conflicts(lawful_review(state)) | active_conflicts(state["review"])
    portfolios = []
    for keys in product(*options):
        assignment = set(keys)
        if any(pair <= assignment for pair in pairings):
            continue
        row = package(keys, state, instance, final=final, certified=True)
        if omit_caps or affordable(row, state["funds"]):
            portfolios.append(row)
    return sorted(portfolios, key=lambda row: (row["value_usd"], row["tco_usd"], tuple(row["winners"].values())))


def clock_qualifies(award_day, notification, debrief=DEBRIEF):
    from datetime import timedelta

    return award_day <= notification <= max(award_day + timedelta(days=10), debrief + timedelta(days=5))
