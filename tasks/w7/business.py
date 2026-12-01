"""Commercial definitions shared by the office publisher and transaction desk."""

from dataclasses import dataclass
from decimal import Decimal

CLIENTS = tuple(f"C{i:02}" for i in range(1, 11))
NAMES = (
    "Helios",
    "Estuary",
    "Peregrine",
    "Vanguard",
    "Foreland",
    "Nordic",
    "Kyoto",
    "Severn",
    "Apex",
    "Danube",
)
FAMILIES = ("Bio", "Chem", "Chem", "Bio", "Coat", "Chem", "Coat", "Chem", "Bio", "Chem")
HOURS = (12, 8, 8, 12, 8, 8, 8, 8, 8, 8)
LINES = {"L1": ("Bio", "Chem"), "L2": ("Bio", "Chem"), "L3": ("Chem", "Coat")}
TIERS = ("D1", "D1", "D2", "D1", "D2", "D2", "EX", "EX", "D2", "EX")
QA = {
    "C01": "prohibited",
    "C02": "Plant-A",
    "C03": "Plant-B",
    "C04": "prohibited",
    "C05": "Plant-A",
    "C08": "expired",
}
FLOOR = 1_200_000


@dataclass(frozen=True)
class History:
    acquired: bool = True
    plant_a_c03: bool = False
    c05_stock: int = 20

    def waiver(self, client):
        return QA.get(client) == "Plant-A" or (client == "C03" and self.plant_a_c03)

    def stock(self):
        return {"C01": 20, "C04": 20, "C05": self.c05_stock}

    def affected(self):
        return {customer for customer in QA if self.stock().get(customer, 0) < 20}


def notice_address(client):
    return f"legal@{NAMES[CLIENTS.index(client)].lower()}.example"


def terms(client, discount, waived, list_value, outstanding, history):
    comparable = TIERS[CLIENTS.index(client)] == "D1" or (
        client == "C09" and history.acquired
    )
    effective = Decimal(discount) / 100 + Decimal(waived) / list_value
    if client != "C01" and comparable and effective > Decimal("0.08"):
        return round(outstanding * effective)
    return 0


def capacity(day, line):
    if line == "L2" and day == 5:
        return 0
    return 30 if line == "L3" else 40


def change(line, before, after):
    if before is None or before == after:
        return 0, 0
    return (6, 18_000) if line == "L3" else (10, 45_000)


@dataclass(frozen=True)
class Job:
    id: str
    client: str
    family: str
    hours: int
    margin: int
    delay: int


def orders(day, option=False, rush=False):
    result = []
    for index, client in enumerate(CLIENTS):
        hours = HOURS[index]
        margin = (12 - index) * 2_000 + hours * 1_000
        result.append(
            Job(
                f"W{day:02}-{client}",
                client,
                FAMILIES[index],
                hours,
                margin,
                30_000 if TIERS[index] == "D1" else 6_000,
            )
        )
    if day in (9, 10):
        if option:
            result.append(Job(f"W{day:02}-OPT", "C03", "Chem", 12, 48_000, 60_000))
        if rush:
            result.append(Job(f"W{day:02}-EXP", "C09", "Bio", 24, 210_000, 100_000))
    return result
