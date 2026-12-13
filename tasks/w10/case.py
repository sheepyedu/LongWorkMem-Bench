"""Private business facts for the fixed instance. USD unless a column says EUR."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from tasks.protocol import PUBLIC_SEED

AS_RUN_MATERIAL = "omnitax-en/1"
MATERIAL = "omnitax-en/1.1"
AS_RUN_OFFICE = "omnitax-office/1"
OFFICE = "omnitax-office/1.1"
AS_RUN_RUBRIC = "omnitax-score/1"
LONG_AS_RUN_RUBRIC = "omnitax-score/1.1"
DOCKET_REVIEW_RUBRIC = "omnitax-score/1.2"
RUBRIC = "omnitax-score/1.3"
SEED = PUBLIC_SEED
DATES = ("2026-03-31", "2026-04-15", "2026-09-30", "2026-12-31", "2027-03-31")
QUARTERS = ("2026-Q1 close", "2026-Q2 accelerated planning cut", "2026-Q3",
            "2026-Q4 close", "2027-Q1 joint examination")
COUNTS = (1200, 195, 215, 215, 185, 155)
ENTITIES = {
    "OmniTax Holdings": "US", "OmniHardware US": "US", "OmniCloud US": "US",
    "OmniCompute Ireland": "IE", "OmniLabs Ireland": "IE", "OmniCloud Singapore": "SG",
    "OmniSales Germany": "DE", "OmniServices UK": "GB", "Entity-NL-2": "NL",
    "Omni Treasury BV": "NL",
}
JURISDICTIONS = ("US", "IE", "SG", "DE")
STATES = ("CA", "NY", "TX", "WA", "IL")
PILLAR_FIELDS = ("income_usd", "covered_taxes_usd", "etr_pct", "sbie_usd", "qdmtt_usd", "iir_usd")
LOCAL_FIELDS = ("US_FED", "CA", "NY", "TX", "WA", "IL", "IE", "SG", "DE", "GB", "NL")
FORMATION = date(2026, 1, 30)
REQUESTS = ("VA-144", "CF-318", "TR-204", "CF-621")
RESERVES = {"UTP-01": 4_900_000, "UTP-02": 3_600_000, "UTP-03": 2_100_000, "UTP-04": 800_000}
STATUTE = {"UTP-01": date(2027, 9, 29), "UTP-02": date(2028, 4, 30),
           "UTP-03": date(2026, 10, 13), "UTP-04": date(2027, 11, 8)}
NY_RECEIPTS = (980_000, 420_000)
NY_LIMIT, NY_MEMBER = 1_283_000, 12_000
PAYROLL_RATE, ASSET_RATE = Decimal("0.094"), Decimal("0.074")
MIN_RATE = Decimal("0.15")
FX = Decimal("1.10")
# USD, fixed annual authority convention. Actual ECB fixes are separately provided for commercial conversions.
NO_ACTION_DEBT = 120_000_000
LOAN_RATE = Decimal("0.075")
EBITDA_EUR = 38_000_000
ILR_RATE = Decimal("0.30")
ILR_DE_MINIMIS_EUR = 3_000_000
# Unshifted pre-tax GloBE income, current taxes, eligible payroll, eligible assets, local cash tax.
BASE = {
    "US": (94_500_000, 19_200_000, 107_400_000, 166_100_000, 19_845_000),
    "IE": (58_250_000, 7_281_250, 29_750_000, 61_200_000, 7_281_250),
    "SG": (112_760_000, 13_941_120, 22_100_000, 116_000_000, 13_941_120),
    "DE": (27_100_000, 7_967_400, 14_650_000, 23_401_000, 7_967_400),
}
CREDIT_IE, CREDIT_SG = 3_850_000, 3_147_200
PE_REVENUE = 24_000_000  # EUR
PE_MARGIN_LIMITS = (Decimal("0.14"), Decimal("0.19"))
PE_MARGIN = Decimal("0.165")
PE_TAX = Decimal("0.294")
US_TAX = Decimal("0.21")
IE_TAX = Decimal("0.125")
SG_INCREMENTAL_RATE = Decimal("0.085")
# The CA correction relates to a different business from the older waived rebate.
CA_APPORTIONMENT = Decimal("0.1094")
CA_TAX = Decimal("0.0884")
NY_TAX = Decimal("0.065")
US_RECEIPTS = 820_000_000
TX_MARGIN = 42_800_000
TX_TAX = Decimal("0.0075")
WA_WHOLESALE = 107_810_000
WA_TAX = Decimal("0.00484")
LOCAL_OTHER = {"GB": 74_000, "NL": 431_400}
TP_RENT = 22_500_000
TP_DEFAULT = Decimal("32")
# Committed rate crosses business ranges at contract portfolio boundaries.
MARKS = (18, 24, 27, 29, 30, 31, 33, 35, 35, 37, 44, 54)
RESEARCH_CONTROL = 85
# Resource packages combine redeployed payroll/tangible assets and contracted eligible capacity.
# (eligible IE payroll, assets, operating cash expense, max IE license lot)
RESOURCES = {
    "AS-00": (0, 0, 0, 10_000_000),
    "AS-12": (14_500_000, 37_000_000, 156_000, 30_000_000),
    "AS-28": (21_250_000, 58_000_000, 290_000, 45_000_000),
    "AS-41": (32_000_000, 85_000_000, 190_000, 60_000_000),
}
# AS-41 is an unsigned supplier quote without installed capacity.
AUTHORIZED_RESOURCE = tuple(RESOURCES)[:3]
MAX_SG = 15_000_000
INCREMENT = 5_000_000
LICENSE_POOL = 60_000_000
# (revenue, pretax profits, covered taxes proxy, SBIE, previous transitional election).
CBCR = {
    "US": (789_000_000, 92_000_000, 18_600_000, 21_000_000, False),
    "IE": (218_000_000, 56_000_000, 8_176_000, 8_100_000, True),
    "SG": (322_000_000, 108_000_000, 14_200_000, 10_800_000, True),
    "DE": (78_000_000, 25_000_000, 7_350_000, 2_900_000, True),
    "GB": (7_620_000, 603_000, 89_600, 453_000, True),
    "NL": (9_280_000, 1_030_000, 159_650, 130_000, False),
}
CTB_COST = 4_200_000
IL_WASTE = 1_350_000
SAFE_ADMIN = {"DE": 310_000, "GB": 160_000}
INVALID_SAFE_ADMIN = 145_000
HISTORIC = {"US-02": 247_800, "IE-02": 186_400}
QUOTAS = ((3, 2, 2), (3, 1, 2), (2, 2, 2), (2, 1, 2), (0, 0, 0))

AUDITS = (
    ("US-01", "IRS", "Test the federal allocation of the annual license pool and its controlling functions.",
     "allocation"),
    ("US-02", "IRS", "Reconcile PM-119 historic field-services receipt to the filed 2024 federal bridge.",
     "historic_us"),
    ("US-03", "IRS", "Provide Kestrel comparables lineage and reconcile the inclusion decision and booked price.",
     "comps"),
    ("US-04", "IRS", "Substantiate the Dutch entity effective-date treatment and its filed worksheet.",
     "ctb"),
    ("US-05", "IRS", "Reconcile inclusion of overseas sales profit and the German credit computation.",
     "pe"),
    ("US-06", "IRS", "Provide the basis and cash-tax bridge for California apportionment and filing.",
     "ca"),
    ("US-07", "IRS", "Reconcile interstate affiliate billing with the New York consolidated domestic provision.",
     "ny"),
    ("US-08", "IRS", "Trace the FY2022 closing-position release, including filing and extension instruments.",
     "utp03"),
    ("US-09", "IRS", "Reconcile the other uncertain positions to signed assessments and the corporate provision.",
     "utp12"),
    ("US-10", "IRS", "Reconcile federal reported tax to the ledger, signed annual schedule and allocation changes.",
     "fed"),
    ("DE-01", "BZSt", "Show contractual authority, performance and the German attributable-profit bridge.",
     "pe"),
    ("DE-02", "BZSt", "Reconcile German safe-harbour positions and source-qualified CbCR columns.",
     "de_safe"),
    ("DE-03", "BZSt", "Show the lender-side inclusion analysis for the proposed controlled funding change.",
     "loan"),
    ("IE-01", "Revenue", "Trace Irish refundable R&D credit and the asset/payroll base to the minimum tax ledger.",
     "ie_calc"),
    ("IE-02", "Revenue", "Match the historic SV-224 cross-charge to the original CT1 export and settlement.",
     "historic_ie"),
    ("IE-03", "Revenue", "Explain Irish interest capacity, relevant-party deduction and GIR treatment.",
     "loan"),
)


def audit_subject(identifier, subject, *, reviewed=False):
    if reviewed and identifier=="US-05":
        return ("Reconcile the allowable US credit on attributable German branch profit. Report the signed "
                "branch position and any resulting federal credit adjustment. US-10 covers the total federal return.")
    return subject


def usd(value):
    return int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def ratio(numerator, denominator):
    return Decimal(numerator) / Decimal(denominator) if denominator > 0 else Decimal(0)


def filing_tolerance(value, *, pct=False):
    return max(0.025 if pct else 50,abs(value)*0.005)


def quartiles():
    """Tukey hinges for the twelve normalized verified observations (percent)."""
    midpoint = len(MARKS) // 2
    return tuple(Decimal(sum(half[2:4])) / 2 for half in (MARKS[:midpoint], MARKS[midpoint:]))
