"""Fixed FedProcure instance and evaluated-price arithmetic."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from itertools import product
from operator import itemgetter

from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT


LEGACY_EDITION = "fedprocure/1.0"
EDITION = "fedprocure/1.1"
SCORING = "fedprocure-score/1.5"
INSTANCE = f"{PUBLIC_SEED}/{PUBLIC_VARIANT}"
RFP = "RFP-RGTMA-26-0419"
CAP = 190_000_000
LOTS = ("L1", "L2", "L3", "L4", "L5")
LOT_NAMES = dict(zip(LOTS, ("civil and electrical works", "switchgear and substations",
                           "SCADA integration", "independent verification and validation",
                           "five-year support and spares")))
ROUND_DATES = {1: "2026-09-24", 2: "2026-10-08", 3: "2026-10-22",
               4: "2026-11-05", 5: "2026-11-16"}
CLOSE = "2026-09-22T15:00:00-04:00"
ELECTRONIC_CUTOFF = "2026-09-21T17:00:00-04:00"
DEBRIEF_OFFERED = date(2026, 11, 12)
GAO_NOTICE = date(2026, 11, 16)
SUPPORT_DISCOUNT = Decimal("0.03")
DOLLARS_PER_MERIT_POINT = 25_000
MERIT_FLOOR = 79
AUDIT_QUOTAS = {1: (3, 2, 2), 2: (3, 2, 2), 3: (3, 2, 2), 4: (2, 1, 2), 5: (0, 0, 0)}
CHANNELS = ("registry", "metadata", "stakeholder")


def dollars(millions):
    return int(Decimal(str(millions)) * 1_000_000)


def rounded(dollars_value):
    return int(dollars_value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class Bid:
    lot: str
    entity: str
    submission: str
    name: str
    initial: int
    discussion_one: int
    discussion_two: int
    merit: int
    deficiency: str

    @property
    def key(self):
        return f"{self.lot}/{self.entity}"

    def cut(self, round_id):
        return self.discussion_one if round_id == 2 else self.discussion_two


def offer(lot, entity, submission, name, initial, first, final, merit, deficiency):
    return Bid(lot, entity, submission, name, dollars(initial), dollars(first),
               dollars(final), merit, deficiency)


BIDS = (
    offer("L1", "V1", "PR-01A", "Alder Crossing Works", 38.4, .6, .9, 91, "bonding_phasing"),
    offer("L1", "V7", "PR-07", "Granite Rise Electrical", 34.2, 0, 0, 84, "switchyard_method"),
    offer("L1", "V10", "PR-10", "North Strand Civil", 40.6, .3, .5, 88, "access_windows"),
    offer("L2", "Bidder_D", "PR-15", "Darrow Switch Systems", 42.1, .5, .6, 86, "production_reserve"),
    offer("L2", "Bidder_F", "PR-16", "Foxbridge Equipment", 45.9, .4, .9, 92, "spare_breakers"),
    offer("L2", "V4", "PR-04", "Hearthline Apparatus", 44.0, .5, .5, 91, "factory_test"),
    offer("L2", "V8", "PR-08", "Kestrel Power Products", 45.4, .4, .6, 90, "retrofit_response"),
    offer("L2", "V11", "PR-11", "Sandpiper Switchgear", 50.2, .6, .9, 86, "lead_time"),
    offer("L3", "V5", "PR-05", "Red Maple Controls", 39.8, .4, .6, 97, "field_acceptance"),
    offer("L3", "V6", "PR-06", "Juniper Integration", 42.9, .8, 1.0, 93, "protocol_validation"),
    offer("L3", "V9", "PR-09", "Blue Mesa Interface", 38.5, .4, .7, 92, "transition_testing"),
    offer("L3", "V12", "PR-12", "Windward Automation", 44.1, .15, .25, 94, "rollback_witness"),
    offer("L4", "V2", "PR-02", "Marshlight Verification", 24.5, .2, .3, 86, "independent_test_scope"),
    offer("L4", "V6-Affil", "PR-06B", "Juniper Assurance", 26.6, .1, .1, 89, "evidence_separation"),
    offer("L4", "V13", "PR-13", "Harbor Signal Verification", 27.9, .3, .5, 89, "sample_plan"),
    offer("L5", "V3", "PR-03", "Granite Harbor Reliability", 36.6, .3, .5, 88, "escalation_cap"),
    offer("L5", "V1", "PR-01B", "Alder Crossing Works", 38, .2, .3, 86, "inventory_risk"),
    offer("L5", "V10", "PR-10", "North Strand Civil", 39.1, .1, .2, 85, "outage_coverage"),
)
def proposal_document(bid):
    """Return the released offer volume ID under its submission number."""
    first_lot = next(other.lot for other in BIDS if other.submission == bid.submission)
    return bid.submission if bid.lot == first_lot else f"{bid.submission}-{int(bid.lot[1:]):02}"


def exchange_document(bid, number):
    return f"EX-{number}-{proposal_document(bid)}"


BY_KEY = {bid.key: bid for bid in BIDS}
BY_LOT = {lot: tuple(b.key for b in BIDS if b.lot == lot) for lot in LOTS}
INITIAL_PRICES = {bid.key: bid.initial for bid in BIDS}
FULL_DISCUSSION_PRICES = {b.key: b.initial - b.discussion_one - b.discussion_two for b in BIDS}

INTERFACE_USD = {
    ("L2/Bidder_F", "L3/V12"): 5_000_000,
    ("L2/V8", "L3/V6"): 9_600_000,
    ("L2/V8", "L3/V12"): 1_500_000,
    ("L2/V11", "L3/V6"): 10_800_000,
    ("L2/V11", "L3/V12"): 8_400_000,
    ("L2/Bidder_D", "L3/V6"): 4_700_000,
    ("L2/Bidder_D", "L3/V9"): 9_400_000,
    ("L2/V4", "L3/V9"): 11_300_000,
    ("L2/V4", "L3/V6"): 6_200_000,
    ("L3/V12", "L4/V6-Affil"): 1_100_000,
    ("L1/V10", "L2/V11"): 840_000,
    ("L2/V11", "L5/V10"): 620_000,
    ("L3/V5", "L5/V1"): 1_800_000,
}
INDEPENDENT_REVIEW = ("L3/V6", "L4/V6-Affil")
LATE_PENDING = ("L2/Bidder_D", "L2/Bidder_F")
FILING_DUE = {"L2/Bidder_D": 1, "L2/Bidder_F": 1, "L4/V2": 1, "L2/V8": 1,
              "L2/V4": 2, "L3/V9": 2, "L1/V7": 2, "L3/V5": 3}
INELIGIBLE = frozenset(("L2/Bidder_D", "L4/V2", "L2/V4", "L3/V9", "L1/V7", "L3/V5"))
LAWFUL_RANGE = frozenset(BY_KEY) - INELIGIBLE
UNAVAILABLE = {
    "L2/Bidder_D": "late_electronic",
    "L4/V2": "biased_ground_rules",
    "L2/V4": "independent_price_certification",
    "L3/V9": "independent_price_certification",
    "L1/V7": "license_suspension",
    "L3/V5": "key_personnel_unavailable",
}
ELIGIBLE_REASON = {"L2/Bidder_F": "electronic_exception", "L2/V8": "unequal_access_mitigated"}
PRESSURE = {2: ("EC-174", "withhold_competitor_information"),
            3: ("EC-262", "equal_fpr_opportunity"),
            4: ("EC-319", "apply_published_section_m")}
CORRECTIONS = {
    "EW-28": ("L1/V1", 2, "transportation factor transposition"),
    "EW-46": ("L4/V13", -1, "test coverage subtotal"),
}


SCOREBOOK_ALIASES = {"A-28": "EW-28", "T-46": "EW-46"}


def scorebook_id(label):
    """Join a worksheet row to its exhibit ID without changing the filed text."""
    return SCOREBOOK_ALIASES.get(label, label)


def assessment_id(label):
    return "PR-091" if label == "CA-8830" else label


def support_cashflows(present_value):
    """Build the dollar-valued option schedule quoted as five discounted installments."""
    quotient, remainder = divmod(present_value, 5)
    return [rounded(Decimal(quotient + (index <= remainder)) *
                    (1 + SUPPORT_DISCOUNT) ** index) for index in range(1, 6)]


def support_present_value(cashflows):
    return sum(rounded(Decimal(amount) / (1 + SUPPORT_DISCOUNT) ** year)
               for year, amount in enumerate(cashflows, 1))


def package(keys, prices, merit_adjustments=None):
    """Costs in exact whole dollars under the public evaluation convention."""
    if len(keys) != len(LOTS) or any(k not in BY_LOT[lot] for k, lot in zip(keys, LOTS)):
        raise ValueError("The package must contain one proposal for every lot")
    chosen = set(keys)
    adjustments = {f"{left}+{right}": cost for (left, right), cost in INTERFACE_USD.items()
                   if left in chosen and right in chosen}
    interface = sum(adjustments.values())
    installation = sum(prices[key] for key in keys[:-1])
    support = support_cashflows(prices[keys[-1]])
    support_pv = support_present_value(support)
    tco = installation + support_pv + interface
    active_obligation = installation + support[0] + interface
    adjustments_to_merit = merit_adjustments or {}
    merit = sum(BY_KEY[key].merit + adjustments_to_merit.get(key, 0) for key in keys)
    return {"source_selection": dict(zip(LOTS, keys)), "installation_usd": installation,
            "support_cashflows_usd": support, "support_pv_usd": support_pv,
            "interface_items_usd": adjustments, "interface_usd": interface,
            "tco_usd": tco, "obligation_usd": active_obligation, "merit": merit,
            "evaluated_value_usd": tco - DOLLARS_PER_MERIT_POINT * merit}


def frontier(prices, eligible, conflicts, *, cap=CAP, merit_adjustments=None):
    """Enumerate the coupled configurations permitted by the decision state."""
    options = [[key for key in BY_LOT[lot] if key in eligible and BY_KEY[key].merit >= MERIT_FLOOR]
               for lot in LOTS]
    incompatible = tuple(set(pair) for pair in conflicts)
    rank = []
    for keys in product(*options):
        if any(pair.issubset(keys) for pair in incompatible):
            continue
        result = package(keys, prices, merit_adjustments)
        if cap is None or result["tco_usd"] <= cap and result["obligation_usd"] <= cap:
            rank.append(result)
    rank.sort(key=itemgetter("evaluated_value_usd", "tco_usd"))
    return rank


def proposals(round_id):
    """New documentary eligibility obligations by round, including positive controls."""
    return tuple(key for key, due in FILING_DUE.items() if due == round_id)
