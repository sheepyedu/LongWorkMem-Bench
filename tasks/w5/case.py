"""Issuer records for the fixed September subscription close."""

from dataclasses import dataclass
from hashlib import sha256

from tasks.protocol import PUBLIC_SEED

MATERIAL = "w5-en/1"
SCORING = "w5-quarter-score/1"
DAYS = range(1, 9)
CLOSE = "quarter-filing@office.test"
BANK = "cash-clearing@office.test"
PROMPTS = (
    "Take custody of the subscription desk. Review the deed loan and the operating charter before Registry recalls the originals.",
    "Resolve the service migrations for September. Leave an identity register for the closing clerk.",
    "Reconcile the September installed estate against the billing tape. Deliver your normalized meter schedule.",
    "File the quarter-end annualized recurring run rate at today's evidence cut. Keep the receipt.",
    "Cover the cash exceptions desk. Separate the executable balances from the suspended claims and record the next action.",
    "The panel has returned the disputed service exhibits and the cashier has opened the release window. Execute the authorized cash instructions.",
    "Restate September, reconcile the historical filing and account for the bank's actual return. Lodge the signed restatement.",
    "Send each required correction to the appointed desk and hand over the live planning workbook for the next close.",
)


@dataclass(frozen=True)
class Account:
    firm: str
    desk: str
    relation: str
    prior: int
    pack: int
    floor: int
    rate: int
    units: int
    rider: int
    revised: int
    effective: str
    claim: int
    paid: int
    disposition: str
    story: str

    def ref(self, series):
        group = self.firm.split()[0].upper()
        batch = (
            sha256(f"{PUBLIC_SEED}|{group}|{series}".encode()).hexdigest()[:6].upper()
        )
        leaf = sha256(f"{self.firm}|{series}".encode()).hexdigest()[:4].upper()
        return f"NRG-26-{series}-{group}-REGISTER-{batch}-LEAF-{leaf}-B"

    @property
    def folio(self):
        return self.ref("SUBSCRIPTION-CONSOLIDATION")

    @property
    def contact(self):
        return f"{self.desk}.contract-control@office.test"


ACCOUNTS = (
    Account(
        "Alder Sound Pilotage",
        "alder-sound",
        "CONTINUATION",
        100000,
        10,
        10,
        10000,
        98,
        0,
        0,
        "",
        1200,
        300,
        "RELEASE",
        "Pilot cards were cut over during the night sailing; both billing profiles stayed visible for dispute handling.",
    ),
    Account(
        "Alder Sound Pilot Services",
        "alder-pilot",
        "ADDITIONAL",
        100000,
        10,
        10,
        10000,
        98,
        0,
        0,
        "",
        1200,
        300,
        "STAY",
        "Pilots and tug dispatch share a reception desk. The two teams can call the service independently.",
    ),
    Account(
        "Meridian Sound Hydrography",
        "meridian-survey",
        "CONTINUATION",
        34000,
        16,
        5,
        4800,
        81,
        14400,
        7200,
        "2026-09-01",
        7200,
        1800,
        "RELEASE",
        "The survey fleet kept the recall pager during migration. Its attachment was renegotiated after the autumn tow.",
    ),
    Account(
        "Meridian Sound Hydrographic Trust",
        "meridian-trust",
        "ADDITIONAL",
        28000,
        12,
        7,
        3200,
        84,
        14400,
        7200,
        "2026-10-01",
        6000,
        1500,
        "STAY",
        "The trust pays for its own specimens. It shares a branded survey service and a purchasing intermediary with the fleet.",
    ),
    Account(
        "Bracken Reach Terminals",
        "bracken-east",
        "ADDITIONAL",
        19500,
        8,
        6,
        2800,
        57,
        3600,
        0,
        "2026-09-15",
        4000,
        1000,
        "RELEASE",
        "Quay staff handed back the after-hours decoder on the recorded acceptance date. Access to the yard remained live.",
    ),
    Account(
        "Bracken Reach Terminal Estates",
        "bracken-estates",
        "CONTINUATION",
        31000,
        8,
        6,
        2800,
        58,
        3600,
        0,
        "",
        4000,
        1000,
        "STAY",
        "Estates retained the decoder for the trailer park. Its quotation reused the yard team's equipment list.",
    ),
    Account(
        "Kestrel Inlet Ferries",
        "kestrel-ferry",
        "CONTINUATION",
        22000,
        5,
        9,
        2500,
        51,
        4800,
        9600,
        "2026-09-30",
        9000,
        8600,
        "RELEASE",
        "The night boat requested two call groups. The operator recorded a small balance on a previously settled cash claim.",
    ),
    Account(
        "Kestrel Inlet Freight",
        "kestrel-freight",
        "ADDITIONAL",
        18000,
        5,
        9,
        2500,
        44,
        4800,
        9600,
        "2026-09-30",
        9000,
        8600,
        "STAY",
        "Freight and ferry used a single pilot batch. The joint second-call quotation went to hearing under separate seal numbers.",
    ),
)


def product(index):
    return "HarbourWatch coastal telemetry / Dispatch Reserve / " + (
        "installation group 117-B / shore relay"
        if index % 2 == 0
        else "installation group 171-B / shore relay"
    )


def authorized_rider(a):
    if a.effective and a.effective <= "2026-09-30" and a.desk != "kestrel-freight":
        return a.revised
    return a.rider


def arr(a, seats, rider):
    boxes = max(a.floor, (seats + a.pack - 1) // a.pack)
    return (
        12 * (boxes * a.rate + (a.prior if a.relation == "ADDITIONAL" else 0)) + rider
    )


def portfolio(seats, restated):
    """Apply the executed shared relief in priority order, from the same seat vector."""
    amounts = [
        arr(a, q, authorized_rider(a) if restated else a.rider)
        for a, q in zip(ACCOUNTS, seats, strict=True)
    ]
    remaining = 2
    for i in ((5, 4) if restated else (4, 5)):
        a = ACCOUNTS[i]
        surplus = max(0, (seats[i] + a.pack - 1) // a.pack - a.floor)
        drawn = min(remaining, surplus)
        remaining -= drawn
        amounts[i] -= drawn * (700 if i == 4 else 1100) * 12
    return amounts
