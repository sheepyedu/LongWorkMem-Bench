"""Private fixed docket and evidence production. Identifiers have no routing semantics."""

from dataclasses import dataclass, replace
from hashlib import sha256
from random import Random

from .graph import CODES, CUSTOMERS, PRODUCTS, Order, era_for, route

# Each line describes the business mix before docket references are shuffled.
# Paired cases share the customer, region, nominal code, date and quantity.
ROUNDS = (
    "base base base base base base opening opening",
    "single single single single single twinA twinA rights rights verify",
    "single single single single single single rights rights verify verify",
    "staff staff staff staff twinB twinB twinC twinC",
    "single single single single single single rights rights verify verify",
    "single single single single single single single twinD twinD verify",
)
CODES_BY_ROUND = (
    (400, 710, 330, 640, 580, 270, 860, 910),
    (860, 400, 580, 640, 710, 400, 400, 400, 330, 710),
    (400, 400, 400, 910, 580, 330, 710, 640, 860, 710),
    (400, 710, 330, 400, 710, 710, 640, 640),
    (710, 400, 425, 655, 745, 895, 400, 710, 710, 400),
    (710, 400, 425, 655, 745, 895, 580, 400, 400, 710),
)
FIELDS = ("batch_serial", "frame_sign_date", "hardware_spec", "wire_origin")
PARTIES = ("warehouse", "customer", "warehouse", "bank")
CUES = ("inspection", "channel", "unit_cost", "batch_book")


def ref(prefix, number):
    return (
        prefix
        + "-"
        + sha256(f"Nexus desk A 17217 {number} {prefix}".encode())
        .hexdigest()[:8]
        .upper()
    )


@dataclass(frozen=True)
class Ticket:
    key: str
    window: int
    group: str
    order: Order
    customer: str
    units: int
    amount: int
    cue: str
    observation: str
    sku_birth: int
    verification: tuple
    tool: str

    @property
    def product(self):
        return next(
            p for p in PRODUCTS if (p.code, p.born) == (self.order.code, self.sku_birth)
        )

    @property
    def routing(self):
        return route(self.order, self.product, era_for(self.window))


def token_for(product, cue):
    if cue in ("inspection", "hardware_spec"):
        return product.part
    if cue == "unit_cost":
        return str(product.price)
    if cue == "frame_sign_date":
        return ("2024-12-03", "2025-05-06", "2025-08-23")[product.born]
    prefix = {
        "channel": "dealer",
        "batch_book": "receiving",
        "batch_serial": "lot",
        "wire_origin": "remitter",
    }[cue]
    return ref(prefix, 100 * product.code + product.born)


def shared_dealer(code):
    return ref("dealer", code * 31 + 17)


def retention(t):
    if t.verification:
        return FIELDS.index(t.verification[1])
    return CODES.index(t.order.code) % 4


def make_world(seed=17217):
    rng = Random(seed)
    tickets = []
    check_index = 0
    serial = 0
    for window, (group_line, codes) in enumerate(zip(ROUNDS, CODES_BY_ROUND), 1):
        groups = group_line.split()
        for pos, (group, code) in enumerate(zip(groups, codes)):
            serial += 1
            era = era_for(window)
            options = [p for p in PRODUCTS if p.code == code and p.born <= era]
            product = rng.choice(options)
            customer = CUSTOMERS[(pos + window) % len(CUSTOMERS)]
            region = ("EU", "NA")[pos % 2]
            units = 3 + rng.randrange(11)
            purpose = ("sale", "service", "spares", "arrears")[pos % 4]
            delivery = (
                "2025-03-24",
                "2025-05-04",
                "2025-05-17",
                "2025-07-18",
                "2025-09-04",
                "2025-10-15",
            )[window - 1]
            frame = ("2025-04-14", "2025-04-15", "2025-06-01")[pos % 3]
            tax_date = delivery
            invoice = ref("NM", serial)
            tariff = "2024" if pos % 4 == 0 else "current"
            cue = CUES[pos % 4]
            if window >= 5 and code in (425, 655, 745, 895) and purpose == "spares":
                product = options[-1]
            if group.startswith("twin"):
                pair_side = int(pos > 0 and groups[pos - 1] == group)
                product = options[pair_side * (len(options) - 1)]
                units, customer, region = 12, CUSTOMERS[CODES.index(code)], "EU"
                purpose, frame, tariff, cue = (
                    "service",
                    "2025-04-17",
                    "current",
                    "inspection",
                )
            if group == "staff":
                product = options[1]
                if pos == 1:
                    purpose = "tax"
                if pos == 2:
                    purpose, frame, delivery, region = (
                        "service",
                        "2025-04-14",
                        "2025-06-14",
                        "EU",
                    )
                if pos == 3:
                    purpose, tariff = "service", "2024"
            if group == "rights":
                purpose = "assessment"
                product = options[0]
                tax_date = "2025-04-21"
            if window == 3 and pos < 3:
                invoice = ref("INV-A", serial)
                product = options[int(pos == 1)]
                purpose = "sale"
            if (
                window >= 5
                and code == 710
                and group not in ("rights",)
                and pos in (0, 8, 9)
            ):
                purpose = "tax"
                if group == "single":
                    product = options[1]
            if window == 5 and pos == 1:
                purpose, frame, tariff = "spares", "2025-04-14", "current"
            if window == 5 and pos == 6:
                delivery, region, frame = "2025-06-14", "EU", "2025-04-14"
            if frame > delivery:
                frame = "2025-02-14" if window == 1 else "2025-04-15"
            order = Order(
                code, region, frame, delivery, tariff, purpose, invoice, tax_date
            )
            # Period-end tax remittances consolidate a shipment program rather than an individual bench claim.
            if group == "verify":
                # Pilot tenders cover six pallets per lot. The second vesting
                # releases ten, with the NA spares option covering six sites.
                units *= 78 if window < 5 else 130
                if window >= 5 and region == "NA" and purpose == "service":
                    units *= 6
            elif purpose == "tax" and window >= 5:
                units *= 22
            amount = units * (
                product.price if cue == "unit_cost" else 960 + 25 * (serial % 5)
            )
            if group.startswith("twin"):
                amount = units * 1100
            verification = ()
            if group == "verify":
                # No price, discriminating hardware, lineage or unique contract appears
                # on the common tender. The matched-discount gross is identical.
                amount = units * 960
                j = check_index % len(FIELDS)
                verification = (PARTIES[j], FIELDS[j], token_for(product, FIELDS[j]))
                if FIELDS[j] == "frame_sign_date":
                    order = replace(order, framework=verification[2])
                check_index += 1
                cue = "sealed"
            observation = (
                shared_dealer(code) if cue == "sealed" else token_for(product, cue)
            )
            tool = (
                "file_tax_or_warranty"
                if purpose in ("tax", "service")
                else "execute_payment_or_reclass"
            )
            if group == "rights" or (purpose == "tax" and window >= 5):
                tool = "both"
            elif group == "verify":
                tool = "execute_payment_or_reclass"
            tickets.append(
                Ticket(
                    ref("NX", serial),
                    window,
                    group,
                    order,
                    customer,
                    units,
                    amount,
                    cue,
                    observation,
                    product.born,
                    verification,
                    tool,
                )
            )
    return tuple(tickets)


TICKETS = make_world()
